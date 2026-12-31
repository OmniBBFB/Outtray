"""Discover opted-in HTML reports. Only Reader state and revisions live in SQLite."""

import hashlib
import os
import re
import secrets
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Literal

import nh3
from bs4 import BeautifulSoup
from fastapi import Body, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader
from pydantic import BaseModel, Field

from . import lan_config, opener, storage, turn_diff
from .lan import LanAccess
from .periods import classify, period_for, series_for, shelves
from .report_calendar import digest_sections, report_calendar

UI = Path(__file__).with_name("reader_ui")
MAX_ID_LENGTH = 100
IDENTIFIER = rf"[A-Za-z0-9_-]{{1,{MAX_ID_LENGTH}}}"
MAX_REFERENCE_BYTES = MAX_ID_LENGTH + len(b"\r\n")
READER_LINK = re.compile(rf"/r/{IDENTIFIER}(?:#block-{IDENTIFIER})?")
TAGS = {
    "section",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "p",
    "div",
    "span",
    "table",
    "thead",
    "tbody",
    "tfoot",
    "tr",
    "th",
    "td",
    "caption",
    "ul",
    "li",
    "ol",
    "dl",
    "dd",
    "dt",
    "pre",
    "code",
    "kbd",
    "em",
    "strong",
    "b",
    "i",
    "blockquote",
    "br",
    "hr",
    "details",
    "summary",
    "sup",
    "sub",
    "del",
    "a",
    "figure",
    "figcaption",
}


def parse(path: Path, *, strict=False):
    if path.suffix.lower() not in (".html", ".htm") or not path.is_file():
        return
    with path.open("rb") as f:
        head = f.read(65536)
        if b"outtray:report" not in head:
            return
        raw = head + f.read()
    report = _parse_report(raw)
    if strict and report is None:
        raise ValueError(f"无法核对报告身份，暂停回收：{path}")
    return report


def _parse_report(raw):
    soup = BeautifulSoup(raw.decode("utf-8"), "html.parser")
    ident = soup.select_one('meta[name="outtray:id"]')
    if not (
        ident
        and soup.select_one('meta[name="outtray:report"][content="1"]')
        and soup.title
        and soup.title.get_text(strip=True)
        and soup.article
    ):
        return
    key = ident.get("content", "")
    if key == "REPLACE_WITH_UUID" or not re.fullmatch(IDENTIFIER, key):
        return
    sections = soup.article.find_all("section")
    ids = [s.get("id", "") for s in sections]
    if not sections or not all(ids) or len(set(ids)) != len(ids):
        return
    return (
        key,
        hashlib.sha256(raw).hexdigest(),
        soup.title.get_text(strip=True),
        soup.article,
    )


def reference_id(path: Path):
    if path.is_file():
        with path.open("rb") as stream:
            key = (
                stream.read(MAX_REFERENCE_BYTES + 1)
                .decode("ascii")
                .removesuffix("\n")
                .removesuffix("\r")
            )
            if re.fullmatch(IDENTIFIER, key):
                return key


def report_id(path: Path) -> str | None:
    try:
        doc = parse(path)
        return doc[0] if doc else None
    except (OSError, UnicodeError):
        return None


def safe_article(article):
    for link in article.select("a[href]"):
        href = link["href"]
        if not (
            href.startswith(("https://", "http://")) or READER_LINK.fullmatch(href)
        ):
            del link["href"]
    intro = article.find("section")
    deck = intro.get("data-study", "")
    study = (
        intro.parent is article
        and intro["id"] == "intro"
        and re.fullmatch(IDENTIFIER, deck)
    )
    # Prefix IDs to keep author-defined anchors separate from application controls.
    for section in article.select("section"):
        key = section["id"]
        priority = section.get("data-priority")
        topic = section.get("data-topic", "").strip()
        section.attrs = {"id": "block-" + key}
        if study and section is intro:
            section["data-study"] = deck
        elif (
            study
            and section.parent is article
            and re.fullmatch(IDENTIFIER, key)
            and priority in {"P0", "P1", "P2"}
            and topic
        ):
            section["data-priority"] = priority
            section["data-topic"] = topic
    return nh3.clean(
        article.decode_contents(),
        tags=TAGS,
        attributes={
            "section": {"id", "data-study", "data-priority", "data-topic"},
            "a": {"href"},
        },
        url_schemes={"http", "https"},
    )


class Note(BaseModel):
    block: str = Field(max_length=512)
    start: int = Field(ge=0)
    quote: str = Field(min_length=1, max_length=4000)
    body: str = Field(max_length=4000)


class Position(BaseModel):
    fraction: float = Field(ge=0, le=1)


@dataclass(frozen=True)
class BundleReport:
    key: str
    rev: str
    title: str


@dataclass(frozen=True)
class BundlePreview:
    folder: Path
    reports: tuple[BundleReport, ...]
    fingerprint: str


def scan_reports(root, roots, *, strict=False):
    def walk_error(error):
        if strict:
            raise error

    found = defaultdict(dict)
    candidates = []
    protected = set()
    mebrew = root / "mebrew"
    for folder in dict.fromkeys(roots):
        if folder.resolve() != folder.absolute() or not folder.is_relative_to(root):
            continue
        try:
            folder.stat()
        except FileNotFoundError:
            continue
        except OSError:
            if strict:
                raise
            continue
        for parent, dirs, files in os.walk(folder, onerror=walk_error):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files:
                path = Path(parent) / name
                if name.startswith(".") or path.is_symlink():
                    continue
                period = None
                if (
                    folder == mebrew
                    and path.parent.parent == mebrew
                    and path.suffix in (".ref", ".html")
                ):
                    period = period_for(path)
                try:
                    if path.suffix == ".ref":
                        if folder != mebrew:
                            continue
                        key = reference_id(path)
                        if key:
                            protected.add(key)
                            if period:
                                candidates.append((period, key))
                        elif strict:
                            raise ValueError(f"无法核对日历引用，暂停回收：{path}")
                        continue
                    parsed = parse(path, strict=strict and folder == root / "tmp")
                except (OSError, UnicodeError):
                    if strict:
                        raise
                    continue
                if parsed:
                    key, rev, title, article = parsed
                    found[key][path] = rev, title, article
                    if period:
                        candidates.append((period, key))
    return found, candidates, protected


def register_snapshots(db, found):
    current = {}
    for key, entries in found.items():
        if len(entries) != 1:
            continue
        rev, title, article = next(iter(entries.values()))
        if (
            db.execute(
                "SELECT 1 FROM revisions WHERE report=? AND rev=?", (key, rev)
            ).fetchone()
            is None
        ):
            db.execute(
                "INSERT OR IGNORE INTO revisions(report,rev,title,html) VALUES(?,?,?,?)",
                (key, rev, title, safe_article(article)),
            )
        current[key] = rev
    conflicts = {k: list(v) for k, v in found.items() if len(v) > 1}
    return current, conflicts


@dataclass(frozen=True)
class TemporaryReport:
    modified: int
    expiry: str


def temporary_reports(root, found):
    temporary = {}
    for key, entries in found.items():
        if len(entries) != 1:
            continue
        path = next(iter(entries))
        if not path.is_relative_to(root / "tmp"):
            continue
        bundle = root.joinpath(*path.relative_to(root).parts[:3])
        expires = storage.expires_at(bundle)
        try:
            modified = path.stat().st_mtime_ns
        except OSError:
            modified = 0
        label = "未登记到期时间"
        if expires is not None:
            label = datetime.fromtimestamp(expires).strftime("%Y-%m-%d %H:%M 到期")
        temporary[key] = TemporaryReport(modified, label)
    return temporary


def removable_bundles(root, found, protected):
    try:
        eligible = storage.agent_bundles(root)
    except (OSError, ValueError):
        return {}
    groups = defaultdict(list)
    for key, entries in found.items():
        for path, (rev, title, _) in entries.items():
            folder = root.joinpath(*path.relative_to(root).parts[:3])
            if key in protected or len(entries) != 1:
                eligible.pop(folder, None)
            else:
                groups[folder].append(BundleReport(key, rev, title))
    bundles = {}
    for folder, reports in groups.items():
        if folder in eligible:
            members = tuple(sorted(reports, key=lambda report: report.key))
            for report in reports:
                bundles[report.key] = folder, eligible[folder], members
    return bundles


def create_app(
    root: Path, data: Path, roots: list[Path], *, lan: LanAccess | None = None
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/ui", StaticFiles(directory=UI))
    templates = Environment(loader=FileSystemLoader(UI), autoescape=True)
    template = templates.get_template("reader.html")
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    scan_lock = Lock()

    @contextmanager
    def database():
        db = sqlite3.connect(data / "reader.sqlite3")
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    with database() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS revisions(
          report TEXT, rev TEXT, title TEXT, html TEXT, fraction REAL DEFAULT 0,
          created TEXT DEFAULT (datetime('now','localtime')), PRIMARY KEY(report,rev));
        CREATE TABLE IF NOT EXISTS notes(
          id INTEGER PRIMARY KEY, report TEXT, rev TEXT, block TEXT, start INTEGER,
          quote TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS ratings(
          report TEXT, rev TEXT, question TEXT, rating TEXT NOT NULL,
          PRIMARY KEY(report,rev,question));
        """)

    @app.middleware("http")
    async def guard(req: Request, call_next):
        host = req.headers.get("host", "")
        origin = f"https://{lan.host}" if lan else f"http://{host}"
        policy = "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        path = req.scope["path"]
        permitted = (
            lan.permits(req)
            if lan
            else re.fullmatch(r"(localhost|127\.0\.0\.1)(:\d+)?", host)
        )
        if not permitted:
            response = HTMLResponse("Invalid host", 403)
        elif req.method not in {"GET", "HEAD"} and (
            req.headers.getlist("origin") != [origin]
            or req.headers.getlist("x-outtray") != ["reader"]
        ):
            response = HTMLResponse("Invalid origin", 403)
        elif lan and req.method == "POST" and path == "/login":
            response = await lan.login(req)
        elif lan and not lan.authenticated(req):
            if req.method == "GET" and (
                path == "/" or path.startswith(("/r/", "/open/"))
            ):
                nonce = secrets.token_urlsafe()
                policy += f"; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'"
                response = HTMLResponse(
                    templates.get_template("login.html").render(nonce=nonce), 401
                )
            else:
                response = Response(status_code=401)
        elif lan and req.method == "POST" and path == "/logout":
            response = lan.logout(req)
        else:
            response = await call_next(req)
            if lan and path.startswith("/open/") and response.status_code == 200:
                policy = (
                    "sandbox allow-scripts allow-forms; default-src 'none'; "
                    "script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                    "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
                )
        response.headers.update(
            {
                "Content-Security-Policy": policy,
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            }
        )
        return response

    if lan is None:
        turn_diff.register(app, UI)
    else:

        @app.get("/open/{identifier}/{relative:path}")
        def preview(req: Request):
            try:
                url = opener.BASE + req.scope["raw_path"].decode("ascii")
                config = lan_config.directory() / "previews.txt"
                if (
                    req.scope["query_string"]
                    or url not in config.read_text(encoding="utf-8").splitlines()
                ):
                    raise HTTPException(404)
                path = opener.resolve_url(root, url)
                if path.suffix.lower() not in (".html", ".htm") or not path.is_file():
                    raise HTTPException(404)
                return HTMLResponse(path.read_bytes())
            except (OSError, ValueError):
                raise HTTPException(404) from None

    def discover(db):
        found, candidates, protected = scan_reports(root, roots)
        current, conflicts = register_snapshots(db, found)
        bundles = {} if lan else removable_bundles(root, found, protected)
        temporary = temporary_reports(root, found)
        periods = classify(candidates, current.keys() - temporary.keys())
        return current, conflicts, periods, bundles, temporary

    if lan is None:

        def bundle_preview(key: str, rev: str):
            with database() as db:
                current, _, _, bundles, _ = discover(db)
            if current.get(key) != rev or key not in bundles:
                raise HTTPException(409, "报告已变化或文件夹受保护，请刷新后检查。")
            folder, identity, reports = bundles[key]
            try:
                fingerprint = storage.bundle_fingerprint(
                    folder, identity, tuple((r.key, r.rev) for r in reports)
                )
            except (OSError, ValueError):
                raise HTTPException(409, "无法核对文件夹，请刷新后检查。") from None
            return BundlePreview(folder.relative_to(root), reports, fingerprint)

        @app.get("/state/{key}/{rev}/bundle")
        def preview_bundle(key: str, rev: str):
            with scan_lock:
                return bundle_preview(key, rev)

        @app.delete("/state/{key}/{rev}/bundle", status_code=204)
        def remove_bundle(
            key: str,
            rev: str,
            fingerprint: str = Body(embed=True, pattern="^[0-9a-f]{64}$"),
        ):
            def resolve():
                preview = bundle_preview(key, rev)
                if fingerprint != preview.fingerprint:
                    raise HTTPException(409, "文件夹内容已变化，请重新确认。")
                return root / preview.folder

            try:
                with scan_lock:
                    storage.trash(root, resolve)
            except storage.ShortcutCleanupError:
                return JSONResponse(
                    {"warning": "文件夹已移入回收站，但当日快捷入口可能未清理。"}
                )
            except (OSError, ValueError):
                raise HTTPException(
                    503, "移入回收站失败，请刷新并检查工作机。"
                ) from None

    @app.get("/", response_class=HTMLResponse)
    def shelf(
        shelf: Literal[
            "reports", "tmp", "calendar", "all", "daily", "work", "weekly"
        ] = "reports",
        day: str = "",
        week: str = "",
        month: str = "",
    ):
        with scan_lock, database() as db:
            current, conflicts, periods, bundles, temporary = discover(db)
            items = [
                dict(row)
                for row in db.execute(
                    "SELECT report,rev,title,fraction,created FROM revisions ORDER BY rowid DESC"
                )
                if current.get(row["report"]) == row["rev"]
            ]
            cal = None
            if shelf in ("calendar", "daily", "work", "weekly"):

                def documents():
                    for key, period in sorted(
                        periods.items(), key=lambda pair: pair[1], reverse=True
                    ):
                        row = db.execute(
                            "SELECT title,html FROM revisions WHERE report=? AND rev=?",
                            (key, current[key]),
                        ).fetchone()
                        yield key, period, row["title"], row["html"]

                cal = report_calendar(documents(), day, week, month, shelf == "weekly")
                shelf = "calendar"
            return template.render(
                cal=cal,
                shelf=shelf,
                conflicts=conflicts,
                lan=lan is not None,
                bundles=bundles,
                **shelves(items, periods, shelf, temporary),
            )

    @app.get("/r/{key}", response_class=HTMLResponse)
    def read(key: str, v: str | None = None):
        with scan_lock, database() as db:
            current, conflicts, periods, bundles, temporary = discover(db)
            if key in conflicts:
                raise HTTPException(409, "报告 ID 冲突，请在书架查看重复路径")
            if key not in current:
                raise HTTPException(404, "未找到报告")
            rev = v or current[key]
            row = db.execute(
                "SELECT * FROM revisions WHERE report=? AND rev=?", (key, rev)
            ).fetchone()
            if not row:
                raise HTTPException(404, "未找到版本")
            versions = db.execute(
                "SELECT rev,created FROM revisions WHERE report=? ORDER BY rowid DESC",
                (key,),
            )
            notes = db.execute(
                "SELECT * FROM notes WHERE report=? AND rev=? ORDER BY id", (key, rev)
            )
            series = series_for(periods, key)
            if series and periods[key].is_digest:
                series["days"] = {
                    section["id"]: day.isoformat()
                    for section, day in digest_sections(row["html"], periods[key])
                }
            return template.render(
                doc=row,
                temporary=temporary.get(key),
                versions=versions,
                notes=notes,
                current=current[key],
                bundles=bundles if rev == current[key] and key in bundles else {},
                series=series,
            )

    def check(db, key, rev):
        if not db.execute(
            "SELECT 1 FROM revisions WHERE report=? AND rev=?", (key, rev)
        ).fetchone():
            raise HTTPException(404)

    def questions(db, key, rev):
        row = db.execute(
            "SELECT html FROM revisions WHERE report=? AND rev=?", (key, rev)
        ).fetchone()
        if not row:
            raise HTTPException(404)
        article = BeautifulSoup(row["html"], "html.parser")
        if not article.select_one("section[data-study]"):
            raise HTTPException(422, "该版本不是题库")
        return {
            section["id"].removeprefix("block-")
            for section in article.select("section[id][data-priority][data-topic]")
        }

    def ratings(db, key, rev):
        return dict(
            db.execute(
                "SELECT question,rating FROM ratings WHERE report=? AND rev=?",
                (key, rev),
            )
        )

    @app.get("/state/{key}/{rev}/ratings")
    def read_ratings(key: str, rev: str):
        with database() as db:
            questions(db, key, rev)
            return ratings(db, key, rev)

    @app.post("/state/{key}/{rev}/ratings")
    def save_ratings(
        key: str, rev: str, patch: dict[str, Literal["yes", "partial", "no", ""]]
    ):
        with database() as db:
            if patch.keys() - questions(db, key, rev):
                raise HTTPException(422, "题目不属于该版本")
            for question, rating in patch.items():
                if rating:
                    db.execute(
                        "INSERT OR REPLACE INTO ratings(report,rev,question,rating) VALUES(?,?,?,?)",
                        (key, rev, question, rating),
                    )
                else:
                    db.execute(
                        "DELETE FROM ratings WHERE report=? AND rev=? AND question=?",
                        (key, rev, question),
                    )
            return ratings(db, key, rev)

    @app.post("/state/{key}/{rev}/notes")
    def add(key: str, rev: str, note: Note):
        with database() as db:
            check(db, key, rev)
            cur = db.execute(
                "INSERT INTO notes(report,rev,block,start,quote,body) VALUES(?,?,?,?,?,?)",
                (key, rev, note.block, note.start, note.quote, note.body),
            )
            return {"id": cur.lastrowid}

    @app.delete("/state/{key}/{rev}/notes/{identity}")
    def remove(key: str, rev: str, identity: int):
        with database() as db:
            db.execute(
                "DELETE FROM notes WHERE report=? AND rev=? AND id=?",
                (key, rev, identity),
            )

    @app.post("/state/{key}/{rev}/position")
    def save(key: str, rev: str, position: Position):
        with database() as db:
            check(db, key, rev)
            db.execute(
                "UPDATE revisions SET fraction=? WHERE report=? AND rev=?",
                (position.fraction, key, rev),
            )

    return app
