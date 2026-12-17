import hashlib

import pytest
from fastapi.testclient import TestClient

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
