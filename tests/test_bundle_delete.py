import hashlib
import shutil

import pytest
from fastapi.testclient import TestClient

from outtray import storage
from outtray.lan import LanAccess
from outtray.reader import create_app

BASE = "http://127.0.0.1:28766"
HEADERS = {"Origin": BASE, "X-Outtray": "reader"}
HTML = """<title>雨夜</title><meta name="outtray:report" content="1">
<meta name="outtray:id" content="rain">
<article><section id="a">雨停了。</section></article>"""
REV = hashlib.sha256(HTML.encode()).hexdigest()
URL = f"/state/rain/{REV}/bundle"


@pytest.fixture
def user(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("STATE", "CONFIG", "DATA"):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name))
    root = tmp_path / "outputs"
    bundle = storage.create(root, "工作", "示例")
    (bundle / "article.html").write_text(HTML)
    (bundle / "附件").mkdir()
    (bundle / "附件/note").write_text("保留")
    app = create_app(root, tmp_path / "db", [root / "agent", root / "mebrew"])
    return root, bundle, TestClient(app, base_url=BASE)


def remove(client, fingerprint, headers=HEADERS):
    return client.request(
        "DELETE", URL, headers=headers, json={"fingerprint": fingerprint}
    )


@pytest.mark.skipif(not shutil.which("gio"), reason="requires gio trash")
def test_trash_whole_bundle_and_restore(user, tmp_path):
    root, bundle, client = user
    other = storage.create(root, "另一个", "示例")
    (other / "article.html").write_text(HTML.replace("rain", "safe"))
    (bundle / "附件/more.html").write_text(
        HTML.replace("rain", "sun").replace("雨夜", "晴天")
    )
    (root / "手建").symlink_to(bundle)
    nested = storage.touch_today(root, bundle / "附件")
    for path in ("/", "/?shelf=all", "/r/rain"):
        assert f'data-bundle="{URL}"' in client.get(path).text
    preview = client.get(URL).json()
    assert preview["folder"] == str(bundle.relative_to(root))
    assert {r["title"] for r in preview["reports"]} == {"雨夜", "晴天"}
    client.post(
        f"/state/rain/{REV}/position", headers=HEADERS, json={"fraction": 0.5}
    ).raise_for_status()
    token = preview["fingerprint"]
    assert remove(client, token, {}).status_code == 403
    assert client.delete(URL, headers=HEADERS).status_code == 422
    assert remove(client, "0" * 64).status_code == 409
    assert bundle.exists()
    assert remove(client, token).status_code == 204
    assert not bundle.exists() and not (root / bundle.name).is_symlink()
    assert not nested.is_symlink()
    assert (root / "手建").is_symlink()
    assert (root / (other.name + "-2")).resolve() == other
    assert client.get("/r/safe").status_code == 200
    for key in ("rain", "sun"):
        assert client.get("/r/" + key).status_code == 404
        assert f'href="/r/{key}"' not in client.get("/").text
    assert remove(client, token).is_error
    trashed = tmp_path / "DATA/Trash/files" / bundle.name
    assert (trashed / "附件/note").read_text() == "保留"
    trashed.rename(bundle)
    assert "50%" in client.get("/").text


@pytest.mark.parametrize("change", ["move", "attachment", "report", "replace", "new"])
def test_stale_confirmation(user, change):
    root, bundle, client = user
    token = client.get(URL).json()["fingerprint"]
    if change == "move":
        bid = (bundle / ".outtray-id").read_text().strip()
        bundle = storage.move(root, bid, "other", bundle.name)
    elif change == "attachment":
        (bundle / "附件/note").write_text("新版")
    elif change == "report":
        (bundle / "article.html").write_text(HTML + "!")
        assert "data-bundle" not in client.get(f"/r/rain?v={REV}").text
    elif change == "replace":
        shutil.copytree(bundle.rename(root / "old"), bundle)
    else:
        (bundle / "new.html").write_text(HTML.replace("rain", "new"))
    assert remove(client, token).status_code == 409
    assert bundle.exists()


@pytest.mark.parametrize(
    "change", ["duplicate", "conflict", "symlink", "marker", "outside", "ref"]
)
def test_protected_bundles(user, change):
    root, bundle, client = user
    token = client.get(URL).json()["fingerprint"]
    marker = bundle / ".outtray-id"
    if change == "duplicate":
        other = storage.create(root, "desk", "copy")
        shutil.copyfile(marker, other / marker.name)
    elif change == "conflict":
        for name in ("one", "two"):
            (bundle / f"{name}.html").write_text(HTML.replace("rain", "sun"))
    elif change == "symlink":
        bundle.symlink_to(bundle.rename(root / "old"))
    elif change == "marker":
        marker.symlink_to(marker.rename(root / "old"))
    elif change == "outside":
        bundle = bundle.rename(root / "agent/misplaced")
    elif change == "ref":
        (bundle / "second.html").write_text(HTML.replace("rain", "sun"))
        daily = root / "mebrew/daily"
        daily.mkdir(parents=True)
        (daily / "2026-01-01.ref").write_text("sun")
    assert f'data-bundle="{URL}"' not in client.get("/").text
    assert client.get(URL).is_error
    assert remove(client, token).is_error
    assert (bundle / "article.html").exists()


def test_missing_trash(user, monkeypatch):
    root, bundle, client = user
    token = client.get(URL).json()["fingerprint"]
    monkeypatch.setenv("PATH", "")
    assert remove(client, token).is_server_error
    assert (bundle / "article.html").is_file()
    assert (root / bundle.name).is_symlink()


@pytest.mark.skipif(not shutil.which("gio"), reason="requires gio trash")
def test_trash_succeeds_even_if_shortcut_state_cannot_be_saved(user, tmp_path):
    _, bundle, client = user
    token = client.get(URL).json()["fingerprint"]
    state = next((tmp_path / "STATE").rglob("today.json"))
    state.with_suffix(".tmp").mkdir()
    response = remove(client, token)
    assert response.status_code == 200
    assert "已移入回收站" in response.json()["warning"]
    assert not bundle.exists()
    assert client.get("/r/rain").status_code == 404


def test_authenticated_lan_cannot_delete(user, tmp_path):
    root, bundle, client = user
    token = client.get(URL).json()["fingerprint"]
    lan = LanAccess("10.1.2.3:8766", lambda password: True)
    base = f"https://{lan.host}"
    app = create_app(root, tmp_path / "db", [root / "agent"], lan=lan)
    remote = TestClient(app, base_url=base, client=("192.168.1.2", 1234))
    headers = {**HEADERS, "Origin": base}
    remote.post("/login", headers=headers, content="abc").raise_for_status()
    for path in ("/", "/r/rain"):
        assert "data-bundle" not in remote.get(path).text
    assert remote.get(URL).status_code == 404
    assert remove(remote, token, headers).status_code == 404
    assert bundle.exists()
