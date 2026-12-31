import hashlib
import os
from datetime import datetime

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from outtray import storage
from outtray.reader import create_app, report_id

HTML = """<!doctype html><html lang="zh"><head><title>雨夜</title>
<meta name="outtray:report" content="1">
<meta name="outtray:id" content="sample_42"></head>
<body><article><section id="first"><h2>你好</h2><p>雨停了。</p>
<script>alert('bad')</script><a href="javascript:alert(1)" onclick="bad()">点</a>
<img src="https://unexpected.invalid/"></section></article></body></html>"""
BASE = "http://127.0.0.1:8766"
HEADERS = {"Origin": BASE, "X-Outtray": "reader"}
REV = hashlib.sha256(HTML.encode()).hexdigest()
STATE = f"/state/sample_42/{REV}"
READ = "/r/sample_42"
STUDY = HTML.replace(
    '<section id="first">',
    """<section id="intro" data-study="csc-agent-interview">
    <a href="/r/sample_42">题库</a><a href="/r/a-b#block-Q01">原文</a>
    <a href="//bad.invalid">外站</a><a href="foo">相对路径</a>
    <a href="/r/../ui">上级</a><a href="/r/a?q=1">参数</a>
    <a href="/r/a#editor">控件</a><a href="/r/a%2Fb">转义</a></section>
    <section id="Q01" data-priority="P0" data-topic="工具 &amp; 安全" onclick="bad()"></section>
    <section id="Q02" data-priority="P1" data-topic="规划"></section>
    <section id="bad" data-priority="P3" data-topic="其他"></section>
    <section id="empty" data-priority="P0" data-topic=" "></section>
    <section id="Q03" data-priority="P2" data-topic="评测">""",
)


def ratings_path(html):
    return f"/state/sample_42/{hashlib.sha256(html.encode()).hexdigest()}/ratings"


@pytest.fixture
def reader(tmp_path):
    folder = tmp_path / "agent"
    folder.mkdir()
    p = folder / "a.html"
    p.write_text(HTML)
    client = TestClient(create_app(tmp_path, tmp_path / "db", [folder]), base_url=BASE)
    return p, client


def test_render_and_isolate(reader):
    p, c = reader
    assert report_id(p) == "sample_42"
    assert c.get("/", headers={"Host": "external.invalid"}).status_code == 403
    assert "雨夜" in c.get("/").text
    page = c.get(READ)
    assert page.status_code == 200
    assert "雨停了" in page.text
    for dangerous in ["alert(", "javascript:", "onclick", "unexpected.invalid"]:
        assert dangerous not in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert c.get("/ui/reader.js").is_success
    assert c.post(STATE + "/position", json={"fraction": 0.5}).status_code == 403
    assert (
        c.post(STATE + "/position", headers=HEADERS, json={"fraction": 2}).status_code
        == 422
    )


def test_moving_and_revising(reader):
    p, c = reader
    c.get(READ).raise_for_status()
    note = {
        "quote": "雨停了",
        "block": "block-first",
        "start": 2,
        "body": "<script>hello()",
    }
    key = c.post(STATE + "/notes", headers=HEADERS, json=note).json()["id"]
    c.post(
        STATE + "/position", headers=HEADERS, json={"fraction": 0.5}
    ).raise_for_status()
    p = p.rename(p.with_name("b.html"))
    page = c.get(READ)
    assert "&lt;script&gt;hello()" in page.text
    assert "50%" in c.get("/").text
    p.write_text(HTML.replace("雨停了", "晴天"))
    latest = c.get(READ).text
    assert "晴天" in latest and "hello()" not in latest
    assert REV in latest
    old = f"{READ}?v={REV}"
    assert "hello()" in c.get(old).text
    c.delete(f"{STATE}/notes/{key}", headers=HEADERS).raise_for_status()
    assert "hello()" not in c.get(old).text


def test_invalid_collisions_and_opt_in(reader):
    p, c = reader
    other = p.with_name("other.html")
    other.write_text(HTML)
    assert c.get(READ).status_code == 409
    assert "ID 重复" in c.get("/").text
    other.write_text(HTML.replace("outtray:report", "other"))
    assert report_id(other) is None
    p.rename(p.parent.parent / "move.html")
    p.symlink_to(p.parent.parent / "move.html")
    assert c.get(READ).status_code == 404


def test_study_metadata_and_reader_links(reader):
    p, c = reader
    p.write_text(STUDY)
    article = BeautifulSoup(c.get(READ).text, "html.parser").article
    assert article.select_one("#block-intro")["data-study"] == "csc-agent-interview"
    question = article.select_one("#block-Q01")
    assert question["data-priority"] == "P0"
    assert question["data-topic"] == "工具 & 安全"
    assert not article.select("script, [onclick]")
    assert [a["href"] for a in article.select("a[href]")] == [
        "/r/sample_42",
        "/r/a-b#block-Q01",
    ]


def test_ratings_shared_patches_and_revisions(reader, tmp_path):
    p, c = reader
    p.write_text(STUDY)
    c.get(READ).raise_for_status()
    path = ratings_path(STUDY)
    assert c.get(path).json() == {}
    first = {"Q01": "yes", "Q02": "partial"}
    assert c.post(path, headers=HEADERS, json=first).json() == first
    other = TestClient(create_app(tmp_path, tmp_path / "db", [p.parent]), base_url=BASE)
    assert other.get(path).json() == first
    patch = {"Q01": "", "Q03": "no"}
    expected = {"Q02": "partial", "Q03": "no"}
    assert other.post(path, headers=HEADERS, json=patch).json() == expected
    assert c.get(path).json() == expected
    revised = STUDY.replace("Q02", "Q04")
    p.write_text(revised)
    new_path = ratings_path(revised)
    assert c.get(new_path).status_code == 404
    assert c.post(new_path, headers=HEADERS, json=first).status_code == 404
    c.get(READ).raise_for_status()
    assert c.get(new_path).json() == {}
    assert c.post(new_path, headers=HEADERS, json=first).status_code == 422
    assert c.get(new_path).json() == {}
    change = {"Q03": "yes"}
    assert c.post(new_path, headers=HEADERS, json=change).json() == change
    assert c.get(path).json() == expected


def test_ratings_reject_invalid_patches_atomically(reader):
    p, c = reader
    p.write_text(STUDY)
    c.get(READ).raise_for_status()
    path = ratings_path(STUDY)
    assert c.post(path, json={"Q01": "yes"}).status_code == 403
    for invalid in [
        {"intro": "yes"},
        {"bad": "no"},
        {"empty": "yes"},
        {"block-Q01": ""},
        {"Q02": "maybe"},
        {"Q02": None},
    ]:
        patch = {"Q01": "yes", **invalid}
        assert c.post(path, headers=HEADERS, json=patch).status_code == 422
    assert c.get(path).json() == {}
    for plain in [
        STUDY.replace('data-study="csc-agent-interview"', ""),
        STUDY.replace('id="intro"', 'id="wrong"'),
    ]:
        p.write_text(plain)
        c.get(READ).raise_for_status()
        response = c.post(ratings_path(plain), headers=HEADERS, json={"Q01": "yes"})
        assert response.status_code == 422


def test_temporary_shelf_and_promotion(tmp_path, monkeypatch):
    temporary, formal = tmp_path / "tmp", tmp_path / "agent"
    bundle = temporary / "examples/2026-12-31_demo"
    bundle.mkdir(parents=True)
    original = bundle / "article.html"
    original.write_text(HTML)
    other = temporary / "samples/2026-12-31_two/report.html"
    other.parent.mkdir(parents=True)
    other.write_text(HTML.replace("sample_42", "older").replace("雨夜", "晨光"))
    os.utime(other, (1, 1))
    expires = datetime(2027, 1, 7, 12, 30)
    monkeypatch.setattr(
        storage,
        "expires_at",
        lambda folder: expires.timestamp() if folder == bundle else None,
    )
    client = TestClient(
        create_app(tmp_path, tmp_path / "db", [formal, temporary]), base_url=BASE
    )

    def page(path):
        response = client.get(path)
        response.raise_for_status()
        return BeautifulSoup(response.text, "html.parser")

    home = page("/")
    assert "雨夜" not in home.text and "晨光" not in home.text
    assert home.select_one('.shelves a[href="/?shelf=tmp"] small').text == "2"
    cards = page("/?shelf=tmp").select(".card")
    assert [link["href"] for link in cards] == [READ, "/r/older"]
    assert "2027-01-07 12:30 到期" in cards[0].text
    assert "未登记到期时间" in cards[1].text
    assert len(page("/?shelf=all").select(".card .expiry")) == 2
    assert "2027-01-07 12:30 到期" in page(READ).select_one(".expiry").text

    note = {"quote": "雨停了", "block": "block-first", "start": 2, "body": "记住"}
    client.post(STATE + "/notes", headers=HEADERS, json=note).raise_for_status()
    assert "雨夜" not in page("/").text
    destination = formal / "examples" / bundle.name
    destination.parent.mkdir(parents=True)
    bundle.rename(destination)
    assert page("/").select_one(".card")["href"] == READ
    assert "雨夜" not in page("/?shelf=tmp").text
    promoted = page(READ)
    assert "记住" in promoted.text and not promoted.select(".expiry")
