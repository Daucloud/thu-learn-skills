from types import SimpleNamespace

import pytest

from thu_learn import cli, submission
from thu_learn.provider import parse_page
from thu_learn.workspace import Workspace


class School:
    user = "demo"
    title = "算例"
    original = b"worksheet"
    sent = None
    attempts = 0

    def courses(self):
        return [dict(id="c", name="天文学", term="demo", teacher="老师")]

    def catalog(self, cid):
        return [
            dict(
                course=cid,
                id="h",
                title=self.title,
                deadline="2099-01-01 23:59:00",
                submitted=self.sent is not None,
                submit_time="2026-01-02" if self.sent else "",
                individual="1",
                online="2",
                graded=False,
            )
        ]

    def announcements(self, cid):
        return []

    def detail(self, cid, hid):
        files = {
            "input": [SimpleNamespace(name="../题目.pdf")],
            "feedback": [],
            "submitted": [],
        }
        if self.sent:
            files["submitted"].append(SimpleNamespace(name="result.pdf"))
        return dict(self.catalog(cid)[0], description="阅读教材"), files

    def download(self, f):
        return self.sent if f.name == "result.pdf" else self.original

    def submit(self, hid, name, data):
        self.attempts += 1
        self.sent = data
        raise TimeoutError()


@pytest.fixture
def ready(tmp_path):
    p = School()
    w = Workspace(tmp_path)
    w.bind(p)
    assert not w.sync(p)["warnings"]
    prepared = w.prepare(p, "h")
    file = prepared["workspace"] / "output/result.pdf"
    file.write_bytes(b"one")
    submission.register(w, "h", file, True)
    return w, p, file, submission.preview(w, p, "h")[0]["token"]


def test_lost_response_and_restart(ready):
    w, p, file, token = ready
    r = submission.execute(w, p, "h", token)
    assert r["status"] == "SUBMITTED"
    w = Workspace(w.root)
    assert (file.parent.parent / "submission/receipt.yaml").is_file()
    with pytest.raises(RuntimeError):
        submission.execute(w, p, "h", token)
    assert p.attempts == 1
    p.sent = b"other"
    assert submission.verify(w, p, "h")["status"] == "SUBMITTED_UNVERIFIED"


@pytest.mark.parametrize(
    "change",
    [
        "account",
        "title",
        "attachment",
        "artifact",
        "existing",
        "token",
        "review",
        "due",
        "offline",
    ],
)
def test_stale_or_unsafe_preview(ready, change):
    w, p, file, token = ready
    if change == "account":
        p.user = "other"
    if change == "title":
        p.title = "updated"
    if change == "attachment":
        p.original = b"new"
    if change == "artifact":
        file.write_bytes(b"two")
    if change == "existing":
        p.sent = b"old"
    if change == "token":
        token = "wrong"
    if change == "review":
        submission.register(w, "h", file, False)
    if change in ("due", "offline"):
        catalog = p.catalog
        updates = {"deadline": "2000-01-01"} if change == "due" else {"online": "0"}
        p.catalog = lambda c: [dict(catalog(c)[0], **updates)]
    with pytest.raises(RuntimeError):
        submission.execute(w, p, "h", token)
    assert not p.attempts


def test_unknown_status_no_retry(ready):
    w, p, file, token = ready

    def lost(*args):
        raise TimeoutError()

    p.submit = lost
    assert submission.execute(w, p, "h", token)["status"] == "VERIFICATION_PENDING"
    with pytest.raises(RuntimeError):
        submission.execute(w, p, "h", token)


def test_prepare_preserves_memory_and_old_files(ready):
    w, p, file, _ = ready
    memory = w.context("c")["memory"]
    memory.write_text("typora")
    w.sync(p)
    assert memory.read_text() == "typora"
    w.prepare(p, "h")
    assert w.state("h") == "READY"
    p.original = b"new"
    w.prepare(p, "h")
    assert w.state("h") == "DOWNLOADED"
    assert len(list((file.parent.parent / "input").iterdir())) == 2


def test_page_roles():
    html = "".join(
        f'<div class="list fujian clearfix"><div class="ftitle"><a href="/downloadFile/{n}">{n}</a></div></div>'
        for n in range(4)
    )
    roles = parse_page(html)
    assert roles["input"][0].name == "0" and roles["submitted"][0].name == "2"
    for bad in [
        html * 2,
        html.replace("/downloadFile", "https://other.example/download"),
    ]:
        with pytest.raises(RuntimeError):
            parse_page(bad)


def test_cli(tmp_path, monkeypatch):
    monkeypatch.setenv("LEARNX_HOME", str(tmp_path))
    monkeypatch.setattr(cli, "Provider", School)

    def run(*args):
        return cli.run(cli.parser().parse_args(args))

    run("sync", "--course", "天文学")
    assert run("hw", "list", "--pending")[0]["course_name"] == "天文学"
    assert run("hw", "prepare", "h")["task"]["description"] == "阅读教材"
    assert run("hw", "phase", "h", "NEEDS_INPUT")["status"] == "NEEDS_INPUT"
    assert run("course", "link", "c", "--path", str(tmp_path))["linked"] == str(
        tmp_path
    )
