"""Create two synthetic cached assignments in an isolated directory. No network."""

from pathlib import Path
from tempfile import mkdtemp

from thu_learn.workspace import Workspace


class Example:
    user = "offline-demo"

    def courses(self):
        return [
            dict(id=id, name=name, term="sample", teacher="示例")
            for id, name in [("de", "德语"), ("astro", "天文学")]
        ]

    def catalog(self, cid):
        return [
            dict(
                course=cid,
                id=cid + "-1",
                deadline="2099-12-31 23:59",
                title="否定词" if cid == "de" else "光谱读图",
                submitted=False,
                graded=False,
            )
        ]

    def announcements(self, cid):
        return []

    def detail(self, cid, hid):
        description = (
            "补全：Ich habe ___ Zeit."
            if cid == "de"
            else "依据教材图 15.3 估计光谱峰值，注明读数误差。"
        )
        return dict(self.catalog(cid)[0], description=description), {
            "input": [],
            "feedback": [],
        }


if __name__ == "__main__":
    ws = Workspace(mkdtemp(prefix="learnx-example-"))
    school = Example()
    ws.bind(school)
    ws.sync(school)
    for row in ws.all("hw"):
        ws.prepare(school, row["id"])
    Path(ws.context("de")["memory"]).write_text("保留题干，答案加下划线。")
    print(ws.root)
