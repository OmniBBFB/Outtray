import json
import sys
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from outtray import opener, storage
from outtray.cli import BASE, application, link, main


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / "outputs"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    b = storage.create(root, "example", "示例")
    client = TestClient(
        application(root, tmp_path / "db"), base_url=BASE, follow_redirects=False
    )
    return root, b, client


@pytest.mark.parametrize(
    "name",
    ["A 空格#100%.md", "示例.ts", "media.mp4", "table.csv", "entry.html", "file.pdf"],
)
def test_move(setup, name):
    root, b, client = setup
    path = b / name
    path.write_text("plain")
    url = link(root, path)
    bid = (b / ".outtray-id").read_text().strip()
    dest = storage.move(root, bid, "new", b.name)
    result = client.get(url)
    if name.endswith((".html", ".pdf")):
        assert result.status_code == 307
        assert "8767/agent/new/" in result.headers["location"]
    else:
        assert result.status_code == 204 and result.content == b""
    assert opener.resolve_url(root, url) == dest / name


def test_report_move_and_conflict(setup):
    root, b, client = setup
    p = b / "index.html"
    p.write_text(
        '<meta name="outtray:report" content="1"><meta name="outtray:id" content="one"><title>T</title><article><section id="x">Hello</section></article>'
    )
    url = link(root, p)
    assert url == BASE + "/r/one"
    assert client.get(url).status_code == 200
    renamed = p.rename(b / "report.html")
    assert link(root, renamed) == url
    p.write_bytes(renamed.read_bytes())
    assert client.get(url).status_code == 409


def test_diff_link_and_portable_redirects(setup, monkeypatch, capsys):
    root, bundle, client = setup
    portable = "http://127.0.0.1:28766"
    thread = "01234567-89ab-cdef-0123-456789abcdef"
    turn = "0189abcd-0123-4567-89ab-0123456789ab"
    for args, expected in [
        (["--diff"], BASE + "/diff"),
        (["--diff", thread, "--turn", turn], f"{BASE}/diff/{thread}?turn={turn}"),
        (["--diff", thread, "--turn", "a+b&c"], f"{BASE}/diff/{thread}?turn=a%2Bb%26c"),
        (
            ["--portable", "--diff", thread, "--turn", turn],
            f"{portable}/diff/{thread}?turn={turn}",
        ),
        (["--portable", "--diff", thread], portable + "/diff/" + thread),
    ]:
        monkeypatch.setattr(sys, "argv", ["outtray", "link", *args])
        main()
        url = capsys.readouterr().out.strip()
        assert url == expected
        assert client.get(url).status_code == 200
    path = bundle / "page.html"
    path.write_text("example")
    monkeypatch.setattr(
        sys, "argv", ["outtray", "--root", str(root), "link", "--portable", str(path)]
    )
    main()
    url = capsys.readouterr().out.strip()
    assert url.startswith(portable + "/open/")
    assert client.get(url).headers["location"].startswith("http://127.0.0.1:28767/")
    assert (
        client.get(link(root, path))
        .headers["location"]
        .startswith("http://127.0.0.1:8767/")
    )
    path.write_text(
        '<meta name="outtray:report" content="1"><meta name="outtray:id" content="port"><title>P</title><article><section id="x">Y</section></article>'
    )
    assert client.get(url).headers["location"] == portable + "/r/port"


@pytest.mark.parametrize(
    "args",
    [
        ["--turn", "a", "file.md"],
        ["--diff", "--turn", "a"],
        ["--diff", "01234567-89ab-cdef-0123-456789abcdef", "--turn", ""],
    ],
)
def test_turn_requires_thread_and_id(monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["outtray", "link", *args])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2


@pytest.mark.parametrize("name", ["secret.md", "internal.csv", ""])
def test_portable_local_only_notice(setup, monkeypatch, name):
    root, bundle, client = setup
    path = bundle / name
    if name:
        path.write_text("private contents")
    popen = Mock()
    monkeypatch.setattr("subprocess.Popen", popen)
    url = link(root, path).replace(BASE, "http://127.0.0.1:28766")
    response = client.get(url)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "工作机" in response.text and "outtray open" in response.text
    assert "private contents" not in response.text
    assert path.name not in response.text
    assert "location" not in response.headers
    assert client.get(url + "?bad").status_code == 404
    popen.assert_not_called()


def test_registered_handler_opt_in(tmp_path, monkeypatch):
    root = tmp_path / "outputs"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    cfg = tmp_path / "outtray/handlers.toml"
    cfg.parent.mkdir()
    cfg.write_text(
        '[[handlers]]\nname="lesson"\nskill="lesson"\nroot="course"\nreader=true\nidentity="opaque"\n'
    )
    b = root / "course/math/lesson"
    b.mkdir(parents=True)
    md = b / "note.md"
    md.write_text("example")
    (b / ".outtray-id").write_text("f" * 32)
    report = b / "index.html"
    report.write_text(
        '<meta name="outtray:report" content="1"><meta name="outtray:id" content="lesson"><title>T</title><article><section id="x">Hello</section></article>'
    )
    c = TestClient(application(root, tmp_path / "db"), base_url=BASE)
    assert c.get(link(root, report)).status_code == 200
    with pytest.raises(FileNotFoundError):
        opener.make_url(root, md)
    cfg.write_text(cfg.read_text().replace("opaque", "native"))
    assert opener.resolve_url(root, opener.make_url(root, md)) == md


@pytest.mark.parametrize("name", ["中文 # %2F.md", "data.csv", "page.html", ""])
@pytest.mark.parametrize("dry", [True, False])
def test_desktop_delivery_url(setup, monkeypatch, capsys, name, dry):
    root, bundle, _ = setup
    path = bundle / name
    if name:
        path.touch()
    url = link(root, path)
    expected = opener.launch(root, opener.make_url(root, path), dry_run=True)
    popen = Mock()
    monkeypatch.setattr("subprocess.Popen", popen)
    flags = ["--dry-run"] if dry else []
    monkeypatch.setattr(
        sys, "argv", ["outtray", "--root", str(root), "open", *flags, url]
    )
    main()
    assert json.loads(capsys.readouterr().out) == expected
    if dry:
        popen.assert_not_called()
    else:
        assert popen.call_args.args == (expected,)


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:8766/open/test",
        "outtray://bundle/" + "a" * 32 + "/file",
        "http://127.0.0.1:8766@evil.example/open/test",
        "HTTP://127.0.0.1:8766/open/test",
        BASE + "/r/report",
        BASE + "/open/" + "a" * 32 + "/%2E%2E/file",
        BASE + "/open/" + "a" * 32 + "/file?query",
    ],
)
def test_untrusted_delivery_url(monkeypatch, url):
    monkeypatch.setattr(sys, "argv", ["outtray", "open", "--dry-run", url])
    with pytest.raises(ValueError):
        main()


def test_desktop_get_has_no_side_effects(setup, monkeypatch):
    root, bundle, client = setup
    popen = Mock()
    monkeypatch.setattr("subprocess.Popen", popen)
    url = link(root, bundle)
    r = client.get(url)
    assert r.status_code == 204 and not r.content
    assert "location" not in r.headers
    assert client.get(url + "?cmd=ls").status_code == 404
    assert client.get(url + "missing.txt").status_code == 404
    assert client.get("/handoff.css").status_code == 404
    popen.assert_not_called()


def test_report_preview_redirect(setup):
    root, b, client = setup
    report = b / "report.html"
    report.write_text(
        '<meta name="outtray:report" content="1"><meta name="outtray:id" content="one"><title>T</title><article><section id="x">Hello</section></article>'
    )
    r = client.get(opener.make_url(root, report))
    assert r.status_code == 307
    assert r.headers["location"] == link(root, report)
