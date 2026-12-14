import hashlib
import json
import re
import sqlite3
from pathlib import Path

import yaml

from .provider import require


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def safe(name):
    return re.sub(r"[^\w. -]", "_", name).strip(". ")[:100] or "item"


def key(ident):
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,128}", ident), "Invalid ID")
    return ident


def child(root, *parts):
    p = root.joinpath(*parts)
    require(
        p.resolve() == p.absolute() and p.resolve().is_relative_to(root.resolve()),
        "Unsafe workspace path",
    )
    return p


def save(path, obj):
    temp = path.with_suffix(".tmp")
    require(not temp.is_symlink(), "Invalid temporary path")
    temp.write_text(yaml.safe_dump(obj, allow_unicode=True))
    temp.replace(path)


class Workspace:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(child(self.root, "state.db"), timeout=15)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS records (kind TEXT,id TEXT,data TEXT, PRIMARY KEY(kind,id))"
        )

    def get(self, kind, id, default=None):
        row = self.db.execute(
            "SELECT data FROM records WHERE kind=? AND id=?", (kind, id)
        ).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, kind, id, value):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO records VALUES (?,?,?)",
                (kind, id, encode(value)),
            )

    def all(self, kind):
        return [
            json.loads(r[0])
            for r in self.db.execute(
                "SELECT data FROM records WHERE kind=? ORDER BY id", (kind,)
            )
        ]

    def bind(self, provider):
        user = digest(provider.user.encode())
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO records VALUES ('config','user',?)",
                (encode(user),),
            )
        require(
            user == self.get("config", "user"),
            "Different account: use a separate LEARNX_HOME",
        )

    def course(self, cid):
        c = self.get("course", key(cid))
        require(c, "Unknown course; sync first")
        return child(self.root, safe(c["term"]), cid)

    def hw(self, hid):
        h = self.get("hw", key(hid))
        require(h, "Unknown homework; sync first")
        return h, child(self.course(h["course"]), "assignments", hid)

    def sync(self, provider, course=None, materials=False):
        errors = []
        courses = provider.courses()
        if course:
            courses = [c for c in courses if course in (c["id"], c["name"])]
            require(len(courses) == 1, "Course missing or ambiguous; use ID")
        for c in courses:
            cid = key(c["id"])
            self.put("course", cid, c)
            root = self.course(cid)
            root.mkdir(parents=True, exist_ok=True)
            for name, content in {
                "COURSE.md": f"# {c['name']}\n{c['teacher']}\n",
                "MEMORY.md": "# 课程偏好与反馈\n",
                "course.yaml": "automation:\n  submission: confirm\n",
            }.items():
                p = child(root, name)
                if not p.exists():
                    p.write_text(content)
            try:
                rows = provider.catalog(cid)
                for h in rows:
                    require(h["course"] == cid, "Course mismatch")
                    self.put("hw", key(h["id"]), h)
                self.put("active", cid, [h["id"] for h in rows])
            except Exception as e:
                errors.append([cid, "homework", type(e).__name__])
            try:
                save(child(root, "announcements.yaml"), provider.announcements(cid))
                if materials:
                    for f, stamp in provider.materials(cid):
                        version = digest(encode([f.id, stamp, f.size]).encode())[:16]
                        path = child(root, "materials", version, safe(f.name))
                        if not path.exists():
                            path.parent.mkdir(parents=True, exist_ok=True)
                            data = provider.download(f)
                            require(data, "Empty course file")
                            with path.open("xb") as out:
                                out.write(data)
            except Exception as e:
                errors.append([cid, "resources", type(e).__name__])
        if course:
            active = self.get("config", "courses", [])
            self.put("config", "courses", sorted(set(active + [courses[0]["id"]])))
        else:
            self.put("config", "courses", [c["id"] for c in courses])
        return dict(courses=courses, warnings=errors)

    def context(self, cid):
        root = self.course(cid)
        return dict(
            root=root,
            linked=self.get("link", cid),
            memory=child(root, "MEMORY.md"),
            course=child(root, "COURSE.md"),
            config=yaml.safe_load(child(root, "course.yaml").read_text()),
            materials=list(root.glob("materials/*/*")),
            history=sorted(
                root.glob("assignments/*/output/*"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )[:12],
        )

    def prepare(self, p, hid):
        h, root = self.hw(hid)
        info, roles = p.detail(h["course"], hid)
        for name in ("input", "working", "output", "review", "submission", "feedback"):
            child(root, name).mkdir(parents=True, exist_ok=True)
        inputs = []
        for role in ("input", "feedback"):
            for f in roles[role]:
                data = p.download(f)
                require(data, "Empty download")
                path = child(root, role, digest(data)[:16] + "-" + safe(f.name))
                if not path.exists():
                    with path.open("xb") as out:
                        out.write(data)
                require(
                    path.read_bytes() == data, "Modified local source; restore it first"
                )
                if role == "input":
                    inputs.append(str(path))
        task = dict(info, inputs=inputs)
        if self.get("task", hid) != task:
            self.put("artifact", hid, None)
            self.put("phase", hid, "DOWNLOADED")
        save(child(root, "assignment.yaml"), task)
        self.put("task", hid, task)
        return dict(task=task, workspace=root, context=self.context(h["course"]))

    def state(self, hid):
        record = self.get("receipt", hid) or self.get("artifact", hid)
        return (
            record["status"]
            if record
            else self.get(
                "phase", hid, "DOWNLOADED" if self.get("task", hid) else "DISCOVERED"
            )
        )
