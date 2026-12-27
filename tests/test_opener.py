from unittest.mock import Mock

import pytest

from outtray import opener

ID = "0123456789abcdef0123456789abcdef"
PREFIX = f"http://127.0.0.1:8766/open/{ID}/"


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    path = tmp_path / "agent" / "测试" / "2026-01-01_demo"
    path.mkdir(parents=True)
    (path / ".outtray-id").write_text(ID + "\n")

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return path


@pytest.mark.parametrize(
    ("name", "mode"),
    [
        ("README.MD", "nvim"),
        ("notes.txt", "nvim"),
        ("+q;echo $HOME.py", "nvim"),
        ("main.ts", "nvim"),
        ("表格.JSON", "terminal"),
        ("foo.jsonl", "terminal"),
        ("x.csv", "terminal"),
        ("a.mp4", "terminal"),
        ("x.wav", "terminal"),
        ("file.xyz", "terminal"),
        ("图.svg", "browser"),
        ("100% #?.PDF", "browser"),
        ("app.html", "browser"),
    ],
)
def test_launch(tmp_path, bundle, name, mode, monkeypatch):
    popen = Mock()
    monkeypatch.setattr(opener.subprocess, "Popen", popen)
    target = bundle / name
    target.touch()
    url = opener.make_url(tmp_path, target)
    assert url.isascii() and url.startswith(PREFIX)
    assert opener.resolve_url(tmp_path, url) == target
    assert opener.kind(target) == mode
    argv = opener.launch(tmp_path, url, dry_run=True)
    popen.assert_not_called()
    if mode == "nvim":
        assert argv[argv.index("--") + 1] == "nvim"
        assert "-u" not in argv and "--clean" not in argv
        assert "set nomodeline noexrc" in argv
        assert argv[-2:] == ["--", str(target)]
    elif mode == "terminal":
        assert argv[0] == "xdg-terminal-exec" and f"--dir={bundle}" in argv
    else:
        assert argv[0] == "xdg-open"
        assert argv[1].startswith("http://127.0.0.1:8767/agent/")
        assert not set("#? ") & set(argv[1])
    opener.launch(tmp_path, url)
    popen.assert_called_once_with(argv, cwd=bundle, start_new_session=True)


def test_move_and_shortcut(tmp_path, bundle):
    shortcut = tmp_path / "demo"
    shortcut.symlink_to(bundle)
    assert opener.make_url(tmp_path, shortcut) == PREFIX
    moved = bundle.rename(bundle.with_name("2026-01-01_moved"))
    assert opener.resolve_url(tmp_path, PREFIX) == moved
    assert opener.kind(moved) == "terminal"


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://127.0.0.1:8766/open/../a",
        PREFIX + "../secret",
        PREFIX + "%2e%2e/secret",
        PREFIX + ".outtray-id",
        PREFIX + "a//b",
        PREFIX + "/etc/passwd",
        PREFIX + "a%2fb",
        PREFIX + "a\\b",
        PREFIX + "a%00",
        PREFIX + "a?cmd=ls",
        PREFIX + "a#b",
        PREFIX + "%ff",
        PREFIX + "%ZZ",
        PREFIX + "link",
        PREFIX + "linkdir/.outtray-id",
    ],
)
def test_invalid_url(tmp_path, bundle, url):
    (bundle / "link").symlink_to(tmp_path)
    (bundle / "linkdir").symlink_to(bundle)
    with pytest.raises(ValueError):
        opener.resolve_url(tmp_path, url)


def test_outside(tmp_path, bundle):
    outside = tmp_path / "outside"
    outside.touch()
    with pytest.raises(ValueError):
        opener.make_url(tmp_path, outside)
