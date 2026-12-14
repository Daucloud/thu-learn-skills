"""Only this module knows about THU's wire format."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup
from thu_cli import LearnService
from thu_cli.core.endpoints import LEARN_BASE, LEARN_DOMAIN
from thu_cli.sdk.learn import LearnClient
from thu_cli.sdk.transport import RemoteFile, csrf_params

CN = timezone(timedelta(hours=8))


def date(value):
    if value.isdigit():
        n = int(value)
        return datetime.fromtimestamp(n / 1000 if n > 10**11 else n, CN)
    dt = datetime.fromisoformat(value)
    return dt.replace(tzinfo=CN) if not dt.tzinfo else dt.astimezone(CN)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def parse_page(html):
    soup = BeautifulSoup(html, "html.parser")
    slots = soup.select("div.list.fujian.clearfix")
    require(len(slots) == 4, "Unrecognized homework page; inspect on Learn")
    roles = {}
    for role, slot in zip(("input", "answer", "submitted", "feedback"), slots):
        files = {}
        for a in slot.select(".ftitle > a[href]") or slot.select(".fl > a[href]"):
            href = a["href"]
            query = parse_qs(urlsplit(href).query)
            url = urljoin(LEARN_BASE, query.get("downloadUrl", [href])[0])
            part = urlsplit(url)
            require(
                part.scheme == "https"
                and part.netloc == LEARN_DOMAIN
                and "download" in part.path.lower(),
                "Unrecognized attachment URL",
            )
            fid = query.get("fileId", [part.path.split("/")[-1]])[0]
            files[fid] = RemoteFile(fid, a.get_text(strip=True) or fid, url)
        require(files or not slot.select("a[href]"), "Unrecognized attachment markup")
        roles[role] = list(files.values())
    return roles


def summary(h):
    return dict(
        id=h.id,
        course=h.course_id,
        title=h.title,
        deadline=h.deadline,
        submitted=h.submitted,
        submit_time=h.submit_time,
        graded=h.graded,
        grade=h.grade,
        comment=h.grade_comment,
        individual=h.completion_type,
        online=h.submission_type,
    )


class Provider:
    def __init__(self):
        self.service = LearnService()
        self.user, sso = self.service.ensure_sso()
        self.client = LearnClient(sso)

    def courses(self):
        term = self.client.current_semester()
        return [
            dict(id=c.id, name=c.name, term=term, teacher=c.teacher)
            for c in self.client.list_courses(semester=term)
        ]

    def catalog(self, cid):
        return [summary(h) for h in self.client.list_course_homeworks(cid)]

    def announcements(self, cid):
        return [
            dict(title=a.title, date=a.published_at, text=a.content_text)
            for a in self.client.list_course_announcements(cid)
        ]

    def materials(self, cid):
        return [
            (f.remote_file, f.uploaded_at) for f in self.client.list_course_files(cid)
        ]

    def detail(self, cid, hid):
        h = self.client.get_homework(cid, hid)
        require(h and h.id == hid and h.course_id == cid, "Homework identity mismatch")
        http = self.client.http
        page = http.get(
            h.url,
            params=csrf_params(http, domain=LEARN_DOMAIN),
            timeout=30,
            allow_redirects=False,
        )
        page.raise_for_status()
        roles = parse_page(page.content)
        detail = self.client.enrich_homework_detail(h)
        return dict(
            summary(h),
            description=detail.description_text or "",
            attachments=[(f.id, f.name) for f in roles["input"]],
        ), roles

    def download(self, file):
        with TemporaryDirectory() as tmp:
            return self.client.download_remote_file(
                file, tmp, filename="payload"
            ).read_bytes()

    def submit(self, hid, name, data):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_bytes(data)
            self.client.submit_homework(hid, attachment=path)
