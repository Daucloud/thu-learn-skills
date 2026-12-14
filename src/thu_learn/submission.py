from datetime import datetime
from pathlib import Path

from .provider import CN, date, require
from .workspace import child, digest, encode, save


def register(ws, hid, file, reviewed):
    _, root = ws.hw(hid)
    path = Path(file).expanduser().resolve()
    task = ws.get("task", hid)
    require(
        task and path.parent == child(root, "output") and path.is_file(),
        "Prepare first and register a file in output/",
    )
    require(not ws.get("receipt", hid), "Already attempted; verify instead")
    data = path.read_bytes()
    require(data and not path.name.startswith("."), "Empty or hidden artifact")
    record = dict(
        id=hid,
        name=path.name,
        sha256=digest(data),
        size=len(data),
        task=digest(encode(task).encode()),
        status="READY" if reviewed else "REVIEWING",
    )
    ws.put("artifact", hid, record)
    ws.put("version", hid + ":" + record["sha256"], record)
    return record


def check(ws, hid):
    _, root = ws.hw(hid)
    a = ws.get("artifact", hid)
    require(a, "Register the deliverable first")
    data = child(root, "output", a["name"]).read_bytes()
    require(
        digest(data) == a["sha256"]
        and digest(encode(ws.get("task", hid)).encode()) == a["task"],
        "File or task changed; review again",
    )
    return a, data


def preview(ws, p, hid):
    ws.bind(p)
    require(not ws.get("receipt", hid), "Already attempted; verify instead")
    a, data = check(ws, hid)
    require(a["status"] == "READY", "Review required")
    task = ws.get("task", hid)
    live, roles = p.detail(task["course"], hid)
    require(
        not live["submitted"] and not live["submit_time"] and not roles["submitted"],
        "Existing submission; will not overwrite",
    )
    require(
        live["online"] == "2" and live["individual"] == "1",
        "Only individual online assignments supported",
    )
    require(date(live["deadline"]) > datetime.now(CN), "Deadline passed")
    originals = task["inputs"]
    require(len(originals) == len(roles["input"]), "Inputs changed")
    for local, remote in zip(originals, roles["input"]):
        raw = p.download(remote)
        require(
            Path(local).read_bytes() == raw
            and Path(local).name.startswith(digest(raw)[:16] + "-"),
            "Original changed; prepare again",
        )
    require(
        encode(dict(live, inputs=originals)) == encode(task),
        "Assignment changed; prepare again",
    )
    plan = dict(
        a,
        course=live["course"],
        title=live["title"],
        deadline=live["deadline"],
        account=ws.get("config", "user")[:12],
    )
    return dict(plan, token=digest(encode(plan).encode())), data


def verify(ws, p, hid):
    ws.bind(p)
    r = ws.get("receipt", hid)
    require(r, "No local attempt")
    _, root = ws.hw(hid)
    live, roles = p.detail(r["course"], hid)
    r.pop("remote_sha256", None)
    r.update(
        status="VERIFICATION_PENDING",
        submit_time=live["submit_time"],
        remote_names=[f.name for f in roles["submitted"]],
    )
    if live["submitted"] and live["submit_time"]:
        r["status"] = "SUBMITTED_UNVERIFIED"
        if len(roles["submitted"]) == 1:
            try:
                r["remote_sha256"] = digest(p.download(roles["submitted"][0]))
            except Exception:
                r["remote_sha256"] = None
            if r["remote_sha256"] == r["sha256"]:
                r["status"] = "SUBMITTED"
    ws.put("receipt", hid, r)
    save(child(root, "submission", "receipt.yaml"), r)
    return r


def execute(ws, p, hid, token):
    plan, data = preview(ws, p, hid)
    require(plan.pop("token") == token, "Preview invalid; review again")
    plan.update(status="VERIFICATION_PENDING", attempted=datetime.now(CN).isoformat())
    with ws.db:
        cursor = ws.db.execute(
            "INSERT OR IGNORE INTO records VALUES ('receipt',?,?)", (hid, encode(plan))
        )
        require(cursor.rowcount == 1, "Concurrent attempt blocked")
    _, root = ws.hw(hid)
    save(child(root, "submission", "receipt.yaml"), plan)
    try:
        p.submit(hid, plan["name"], data)
    except Exception as exc:
        plan["write_error"] = type(exc).__name__
        ws.put("receipt", hid, plan)
    try:
        return verify(ws, p, hid)
    except Exception:
        return plan
