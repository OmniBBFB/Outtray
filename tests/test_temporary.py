import json
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from outtray import cli, opener, storage


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("STATE", "CONFIG", "DATA"):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name))
    config = tmp_path / "CONFIG/outtray"
    config.mkdir(parents=True)
    shutil.copyfile("install/handlers.toml", config / "handlers.toml")
    return tmp_path / "outputs"


@pytest.fixture
def run(root, capsys, monkeypatch):
    def command(*args):
        monkeypatch.setattr(
            sys, "argv", ["outtray", "--root", str(root), *map(str, args)]
        )
        cli.main()
        return capsys.readouterr().out.strip()

    return command


def report(bundle):
    path = bundle / "index.html"
    path.write_text(
        '<meta name="outtray:report" content="1"><meta name="outtray:id" content="tmp1">'
        '<title>阅读样例</title><article><section id="one">下雨</section></article>'
    )
    return path


def test_promote_preserves_links(root, run):
    bundle = Path(run("create", "demo", "preview"))
    assert bundle.parent == root / "tmp/demo"
    assert not (root / bundle.name).is_symlink()
    formal = Path(run("create", "--formal", "demo", "long-term"))
    assert formal.parent == root / "agent/demo"
    path = report(bundle)
    url = run("link", path)
    assert url == cli.BASE + "/r/tmp1"
    asset = bundle / "data.csv"
    asset.write_text("data")
    asset_url = run("link", asset)
    client = TestClient(cli.application(root, cli.data_home()), base_url=cli.BASE)
    assert "阅读样例" not in client.get("/").text
    assert "阅读样例" in client.get("/?shelf=tmp").text
    client.get(url).raise_for_status()
    (bundle / "README.md").write_text("[阅读](index.html)")
    bid = (bundle / ".outtray-id").read_text().strip()
    dest = Path(run("promote", bid, "--workspace", "work"))
    assert dest == root / "agent/work" / bundle.name
    assert not bundle.exists()
    assert opener.resolve_url(root, asset_url) == dest / asset.name
    assert run("link", dest / path.name) == url
    assert client.get(url).status_code == 200
    assert "阅读样例" in client.get("/").text
    assert "阅读样例" not in client.get("/?shelf=tmp").text


def test_expire_only_registered_due_packages(root, run, monkeypatch):
    due = Path(run("create", "desk", "due"))
    (due / "data.csv").write_text("example")
    other = Path(run("create", "desk", "later"))
    formal = Path(run("create", "--formal", "desk", "formal"))
    foreign = due.parent / "2026-01-01_foreign"
    foreign.mkdir()
    (foreign / ".outtray-id").write_text("c" * 32)
    assert not json.loads(run("expire", "--dry-run"))
    now = storage.expires_at(other) + 1
    monkeypatch.setattr("time.time", lambda: now)
    assert Path(run("renew", other)) == other
    assert json.loads(run("expire", "--dry-run")) == [str(due)]
    assert due.is_dir()
    if not shutil.which("gio"):
        pytest.skip("requires gio trash")
    assert json.loads(run("expire")) == [str(due)]
    assert not due.exists()
    restored = root.parent / "DATA/Trash/files" / due.name
    assert (restored / "data.csv").read_text() == "example"
    restored.rename(due)
    assert not json.loads(run("expire"))
    assert all(p.is_dir() for p in (formal, foreign, due, other))


@pytest.mark.parametrize("reason", ["ref", "notes", "conflict", "renewed"])
def test_expiry_rechecks_protections(root, run, reason, monkeypatch):
    bundle = Path(run("create", "test", "protected"))
    path = report(bundle)
    if reason == "ref":
        folder = root / "mebrew/daily"
        folder.mkdir(parents=True)
        (folder / "2026-12-01.ref").write_text("tmp1")
    elif reason == "notes":
        from outtray.reader import parse

        client = TestClient(cli.application(root, cli.data_home()), base_url=cli.BASE)
        client.get(run("link", path)).raise_for_status()
        client.post(
            f"/state/tmp1/{parse(path)[1]}/notes",
            headers={"Origin": cli.BASE, "X-Outtray": "reader"},
            json=dict(quote="下雨", start=0, block="block-one", body="留存"),
        ).raise_for_status()
        path.write_text(path.read_text().replace("下雨", "天晴"))
    elif reason == "conflict":
        shutil.copyfile(path, bundle / "copy.html")
    else:
        trash = storage.trash

        def renew_first(root, resolve):
            storage.renew(root, bundle)
            trash(root, resolve)

        monkeypatch.setattr(storage, "trash", renew_first)
    now = storage.expires_at(bundle) + 1
    monkeypatch.setattr("time.time", lambda: now)
    assert not json.loads(run("expire"))
    assert path.exists()


@pytest.mark.parametrize("issue", ["report", "encoding", "ref"])
def test_uncertain_identity_stops_expiry(root, run, monkeypatch, issue):
    bundle = Path(run("create", "desk", "hold"))
    path = report(bundle)
    if issue == "ref":
        folder = root / "mebrew/daily"
        folder.mkdir(parents=True)
        (folder / "2026-12-01.ref").write_text("???")
    elif issue == "encoding":
        path.write_bytes(path.read_bytes() + bytes([255]))
    else:
        path.write_text(path.read_text().split("<article>")[0])
    now = storage.expires_at(bundle) + 1
    monkeypatch.setattr("time.time", lambda: now)
    with pytest.raises(ValueError):
        run("expire")
    assert path.is_file()
