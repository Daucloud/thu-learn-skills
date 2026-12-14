import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from . import submission
from .provider import CN, Provider, date, require
from .workspace import Workspace


def parser():
    cli = argparse.ArgumentParser(prog="learnx")
    sub = cli.add_subparsers(dest="group", required=True)
    sub.add_parser("doctor")
    auth = sub.add_parser("auth")
    auth.add_argument("action", choices=["login", "status"])
    auth.add_argument("--user")
    sync = sub.add_parser("sync")
    sync.add_argument("--course")
    sync.add_argument("--materials", action="store_true")
    for group, actions in {
        "course": "list context link",
        "hw": "list show prepare phase",
        "artifact": "list register check",
        "submit": "preview execute verify",
        "feedback": "sync",
    }.items():
        cmds = sub.add_parser(group).add_subparsers(dest="action", required=True)
        for action in actions.split():
            cmd = cmds.add_parser(action)
            if action not in ("list", "sync") or group == "artifact":
                cmd.add_argument("id")
            if action == "link":
                cmd.add_argument("--path", required=True, type=Path)
            if action == "register":
                cmd.add_argument("file")
                cmd.add_argument("--reviewed", action="store_true")
            if action == "phase":
                cmd.add_argument(
                    "phase", choices=["IN_PROGRESS", "NEEDS_INPUT", "REVIEWING"]
                )
            if action == "execute":
                cmd.add_argument("--token", required=True)
            if group == "hw" and action == "list":
                cmd.add_argument("--pending", action="store_true")
                cmd.add_argument(
                    "--due-within", type=lambda s: int(s.removesuffix("d"))
                )
    return cli


def run(args):
    group = args.group
    root = Path(os.environ.get("LEARNX_HOME", "~/LearnX")).expanduser().resolve()
    if group == "doctor":
        return dict(
            root=root, python=sys.version.split()[0], sdk="thu-cli", connected=False
        )
    action = getattr(args, "action", None)
    if group == "auth":
        command = [
            str(
                Path(sys.executable).with_name("thu.exe" if os.name == "nt" else "thu")
            ),
            "auth",
            action,
        ]
        if args.user:
            command += ["--user", args.user]
        sys.exit(subprocess.call(command))
    ws = Workspace(root)
    if group in ("sync", "feedback", "submit") or action == "prepare":
        p = Provider()
        ws.bind(p)
    if group == "sync":
        return ws.sync(p, args.course, args.materials)
    if group == "feedback":
        result = ws.sync(p)
        result["feedback"] = [h for h in ws.all("hw") if h["graded"]]
        return result
    hid = getattr(args, "id", None)
    if group == "course":
        if action == "list":
            return ws.all("course")
        ws.course(hid)
        if action == "link":
            require(args.path.is_dir(), "Directory not found")
            ws.put("link", hid, str(args.path.resolve()))
        return ws.context(hid)
    if group == "hw" and action == "list":
        now = datetime.now(CN)
        rows = []
        for cid in ws.get("config", "courses", []):
            for id in ws.get("active", cid, []):
                h = ws.get("hw", id)
                if args.pending and h["submitted"]:
                    continue
                try:
                    due = date(h["deadline"])
                except (ValueError, OverflowError, OSError):
                    due = None
                if (
                    args.due_within is not None
                    and due
                    and not now <= due <= now + timedelta(days=args.due_within)
                ):
                    continue
                rows.append(
                    dict(
                        h,
                        course_name=ws.get("course", cid)["name"],
                        due=due.isoformat() if due else None,
                        local=ws.state(id),
                    )
                )
        return sorted(rows, key=lambda h: h["due"] or "")
    h, path = ws.hw(hid)
    if group == "hw":
        if action == "prepare":
            return ws.prepare(p, hid)
        if action == "phase":
            require(
                ws.get("task", hid) and not ws.get("receipt", hid),
                "Cannot change phase",
            )
            ws.put("artifact", hid, None)
            ws.put("phase", hid, args.phase)
        return dict(
            summary=h,
            task=ws.get("task", hid),
            workspace=path,
            status=ws.state(hid),
            receipt=ws.get("receipt", hid),
        )
    if group == "artifact":
        if action == "register":
            return submission.register(ws, hid, args.file, args.reviewed)
        if action == "check":
            return submission.check(ws, hid)[0]
        return [a for a in ws.all("version") if a["id"] == hid]
    if action == "preview":
        return submission.preview(ws, p, hid)[0]
    if action == "execute":
        return submission.execute(ws, p, hid, args.token)
    return submission.verify(ws, p, hid)


def main():
    os.umask(0o077)
    try:
        result = run(parser().parse_args())
        print(json.dumps(result, ensure_ascii=False, default=str))
        if isinstance(result, dict) and (
            result.get("warnings")
            or result.get("status") in ("VERIFICATION_PENDING", "SUBMITTED_UNVERIFIED")
        ):
            sys.exit(2)
    except Exception as e:
        msg = (
            str(e)
            if type(e) is RuntimeError
            else "Check arguments, local files and thu auth status"
        )
        print(json.dumps({"error": type(e).__name__, "message": msg}), file=sys.stderr)
        sys.exit(1)
