import shutil
from datetime import date, timedelta

import pytest

from outtray import storage as s


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    return tmp_path / "outputs"


def test_lifecycle(root):
    bundle = s.create(root, "工作", "示例")
    bid = (bundle / ".outtray-id").read_text().strip()
    assert s.locate(root, bid) == bundle
    with pytest.raises(FileExistsError):
        s.create(root, "工作", "示例")
    link = root / bundle.name
    assert link.resolve() == bundle
    (bundle / "note").write_text("a")
    target = s.move(root, bid, "life", "2026-01-01_测试")
    assert not link.is_symlink()
    assert (target / "note").read_text() == "a"
    assert s.locate(root, bid) == target
    assert s.touch_today(root, target) == root / target.name
    shutil.copytree(target, bundle)
    with pytest.raises(ValueError, match="Duplicate"):
        s.locate(root, bid)


def test_conflict(root):
    first = s.create(root, "foo", "one")
    second = s.create(root, "bar", "one")
    assert s.touch_today(root, second) == root / f"{first.name}-2"
    with pytest.raises(FileExistsError):
        s.move(root, (first / ".outtray-id").read_text().strip(), "bar", second.name)
    assert first.exists() and second.exists()


def test_cleanup(root, monkeypatch):
    a, b, c = [s.create(root, "desk", slug) for slug in "abc"]
    link = root / a.name
    link.unlink()
    link.symlink_to(a)
    (root / "other").symlink_to(c)
    assert s.clean_today(root) == []

    class Tomorrow(date):
        @classmethod
        def today(cls):
            return date.today() + timedelta(days=1)

    monkeypatch.setattr(s, "date", Tomorrow)
    s.touch_today(root, c)
    assert s.clean_today(root) == [root / b.name]
    assert link.is_symlink() and (root / c.name).is_symlink()
    assert (root / "other").is_symlink()
    assert b.is_dir()


def test_dispatch(root):
    path = root.parent / "config/outtray/handlers.toml"
    path.parent.mkdir(parents=True)
    path.write_text(
        '[[handlers]]\nname="course"\nskill="bilibili-render-pdf"\nroot="shizhi"\nreader=true'
    )
    special = s.dispatch(root, "course")
    assert special["identity"] == "opaque" and special["reader"]
    assert s.dispatch(root, "bilibili-render-pdf") == special
    folder = root / "shizhi/BV123"
    folder.mkdir(parents=True)
    assert s.dispatch(root, "agent", s.touch_today(root, folder)) == special
    assert not (folder / ".outtray-id").exists()
    with pytest.raises(ValueError):
        s.dispatch(root, "outtray", folder)
    with pytest.raises(ValueError):
        s.dispatch(root, "unknown")
    path.write_text(path.read_text().replace("shizhi", "../shizhi"))
    with pytest.raises(ValueError):
        s.handlers(root)


def test_paths(root):
    with pytest.raises(ValueError):
        s.create(root, "../", "x")
    with pytest.raises(ValueError):
        s.create(root, "ok", "/tmp")
    (root / "agent").mkdir(parents=True)
    (root / "agent/foo").symlink_to(root.parent)
    with pytest.raises(ValueError):
        s.create(root, "foo", "outside")
    with pytest.raises(ValueError):
        s.locate(root, "bad")
