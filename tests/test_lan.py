import hashlib
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from outtray import lan_config, opener
from outtray.lan import LanAccess, private_ipv4
from outtray.reader import create_app

HOST = "10.1.2.3:8766"
BASE = f"https://{HOST}"
HEADERS = {"Origin": BASE, "X-Outtray": "reader"}
PASSWORD = " 演示密码 "
REPORT = """<title>雨夜</title><meta name="outtray:report" content="1">
<meta name="outtray:id" content="rain">
<article><section id="a">雨停了。</section></article>"""
REV = hashlib.sha256(REPORT.encode()).hexdigest()
POSITION = f"/state/rain/{REV}/position"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    folder = tmp_path / "agent"
    folder.mkdir()
    (folder / "rain.html").write_text(REPORT)
    access = LanAccess(HOST, lambda password: password == PASSWORD)
    app = create_app(tmp_path, tmp_path / "db", [folder], lan=access)
    with TestClient(app, base_url=BASE, client=("192.168.1.2", 1234)) as c:
        yield c


def test_private_ipv4():
    for ip in ["10.0.0.1", "172.16.0.1", "172.31.255.254", "192.168.7.1"]:
        assert private_ipv4(ip)
    for ip in [
        "0.0.0.0",
        "127.0.0.1",
        "169.254.1.1",
        "172.15.1.1",
        "172.32.1.1",
        "100.64.0.1",
        "203.0.113.1",
        "::1",
        "::ffff:10.0.0.1",
        "localhost",
    ]:
        assert not private_ipv4(ip)


def test_network_boundary(client):
    assert client.get("/", headers={"Host": "10.1.2.3"}).status_code == 403
    assert (
        client.get(
            f"http://{HOST}/", headers={"X-Forwarded-Proto": "https"}
        ).status_code
        == 403
    )
    outside = TestClient(client.app, base_url=BASE, client=("203.0.113.3", 1234))
    assert outside.get("/", headers={"X-Forwarded-For": "10.1.2.4"}).status_code == 403


def test_gated_reader_and_logout(client):
    for path in ["/", f"/r/rain?v={REV}"]:
        response = client.get(path)
        assert response.status_code == 401
        assert "访问密码" in response.text and "雨" not in response.text
        assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
        assert response.headers["Cache-Control"] == "no-store"
    assert client.get("/ui/reader.js").status_code == 401
    assert client.post(POSITION, headers=HEADERS).status_code == 401
    ratings = f"/state/rain/{REV}/ratings"
    assert client.get(ratings).status_code == 401
    assert client.post(ratings, headers=HEADERS, json={}).status_code == 401
    assert client.post("/login", content=PASSWORD).status_code == 403
    assert (
        client.post("/login", headers={"Origin": BASE}, content=PASSWORD).status_code
        == 403
    )

    login = client.post("/login", headers=HEADERS, content=PASSWORD)
    assert login.status_code == 204
    cookie = login.headers["Set-Cookie"].lower()
    for attribute in [
        "__host-outtray=",
        "httponly",
        "secure",
        "samesite=strict",
        "path=/",
        "max-age=",
    ]:
        assert attribute in cookie
    assert "domain=" not in cookie
    assert "雨停了" in client.get(f"/r/rain?v={REV}").text
    assert client.get("/ui/reader.js").status_code == 200
    assert client.get("/open/anything").status_code == 404
    position = {"fraction": 0.5}
    foreign = {**HEADERS, "Origin": "https://other.invalid"}
    assert client.post(POSITION, headers=foreign, json=position).status_code == 403
    client.post(POSITION, headers=HEADERS, json=position).raise_for_status()
    assert "50%" in client.get("/").text

    saved = client.cookies["__Host-outtray"]
    assert client.post("/logout", headers=HEADERS).status_code == 204
    assert "__Host-outtray" not in client.cookies
    assert (
        client.get("/", headers={"Cookie": f"__Host-outtray={saved}"}).status_code
        == 401
    )


def test_lan_preview_requires_login_and_exact_opt_in(client, tmp_path):
    folder = tmp_path / "agent" / "demo" / "bundle"
    folder.mkdir(parents=True)
    (folder / ".outtray-id").write_text("a" * 32)
    preview = folder / "index.html"
    preview.write_text("<script>document.title = '样稿'</script>")
    url = opener.make_url(tmp_path, preview)
    path = url.removeprefix(opener.BASE)
    config = lan_config.directory() / "previews.txt"
    config.parent.mkdir(parents=True)

    login = client.get(path)
    assert login.status_code == 401
    assert "访问密码" in login.text and "样稿" not in login.text
    assert "sandbox" not in login.headers["Content-Security-Policy"]
    client.post("/login", headers=HEADERS, content=PASSWORD).raise_for_status()
    assert client.get(path).status_code == 404
    config.write_text(url + "\n")
    page = client.get(path, follow_redirects=False)
    assert page.status_code == 200 and page.content == preview.read_bytes()
    assert page.headers["Content-Type"].startswith("text/html")
    assert page.headers["Cache-Control"] == "no-store"
    policy = page.headers["Content-Security-Policy"]
    assert "sandbox allow-scripts" in policy and "allow-same-origin" not in policy
    assert "default-src 'none'" in policy and "form-action 'none'" in policy
    assert "script-src 'unsafe-inline'" in policy
    assert "style-src 'unsafe-inline'" in policy
    assert "sandbox" not in client.get("/").headers["Content-Security-Policy"]
    assert client.get(path + "?v=1").status_code == 404

    (folder / "other.html").write_text("other")
    assert client.get(path.replace("index", "other")).status_code == 404
    config.write_text("")
    assert client.get(path).status_code == 404


def test_lan_preview_rejects_non_html_and_symlinks(client, tmp_path):
    folder = tmp_path / "agent" / "demo" / "bundle"
    folder.mkdir(parents=True)
    (folder / ".outtray-id").write_text("b" * 32)
    (folder / "file.txt").write_text("private")
    (folder / "link.htm").symlink_to(folder / "file.txt")
    (folder / "folder.html").mkdir()
    paths = [
        f"/open/{'b' * 32}/{name}" for name in ("file.txt", "link.htm", "folder.html")
    ]
    config = lan_config.directory() / "previews.txt"
    config.parent.mkdir(parents=True)
    config.write_text("\n".join(opener.BASE + path for path in paths))
    client.post("/login", headers=HEADERS, content=PASSWORD).raise_for_status()
    for path in paths:
        assert client.get(path).status_code == 404


def test_session_expires_on_server(client, monkeypatch):
    now = 100
    monkeypatch.setattr("outtray.lan.monotonic", lambda: now)
    client.post("/login", headers=HEADERS, content=PASSWORD).raise_for_status()
    assert client.get("/").status_code == 200
    now += 12 * 3600
    assert client.get("/").status_code == 401


def test_login_limits(client, monkeypatch):
    now = 100
    monkeypatch.setattr("outtray.lan.monotonic", lambda: now)
    assert client.post("/login", headers=HEADERS, content="雨" * 86).status_code == 413
    short = {**HEADERS, "Content-Length": "1"}
    assert client.post("/login", headers=short, content="x" * 257).status_code == 413
    assert (
        client.post("/login", headers=HEADERS, content=iter([b"x"])).status_code == 411
    )

    def attempt(_):
        return client.post("/login", headers=HEADERS, content="wrong").status_code

    with ThreadPoolExecutor(max_workers=8) as workers:
        assert sorted(workers.map(attempt, range(8))) == [401] * 5 + [429] * 3
    other = TestClient(client.app, base_url=BASE, client=("10.9.8.7", 1234))
    assert other.post("/login", headers=HEADERS, content=PASSWORD).status_code == 429
    now += 60
    assert other.post("/login", headers=HEADERS, content=PASSWORD).status_code == 204
