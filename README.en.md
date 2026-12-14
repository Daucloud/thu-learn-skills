# THU Learn Skills

[中文](README.md) · Unofficial Codex skill for Tsinghua Web Learning. A pinned thu-cli SDK reads course data; SQLite and local files preserve assignment state, references and review history between sessions. The host agent creates and reviews deliverables.

**Preview:** tested offline only. Real SSO, site compatibility, uploads and other agent hosts remain unverified.

With Python 3.11+, Git and uv installed, clone this repository and run:

```sh
python3 scripts/install.py
.venv/bin/learnx doctor
demo_dir="$(.venv/bin/python scripts/demo.py)"
LEARNX_HOME="$demo_dir" .venv/bin/learnx hw list --pending
```

The installer links this checkout into Codex's skills directory. Keep the checkout in place. Use a local terminal for `.venv/bin/learnx auth login --user STUDENT_ID`, then open a new session and ask “$thu-learn list my assignments due this week.” Use separate LEARNX_HOME directories per account (default ~/LearnX), outside the repository. Files read by your agent can be shared with its model.

Only first-time, single-attachment, individual online submissions before the deadline are supported. Preview is read-only; execute sends a real submission. Review and authorization are host responsibilities. For ambiguous results use verify, never retry automatically. See [SKILL.md](SKILL.md) for workflows. MIT.
