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


def test_temporary_lifecycle(root, monkeypatch):
    now = 1_800_000_000.0
    monkeypatch.setattr(s.time, "time", lambda: now)
    bundle = s.create(root, "工作", "报告", temporary=True)
    bid = (bundle / ".outtray-id").read_text().strip()
    assert s.dispatch(root, path=bundle) == s.dispatch(root, "tmp")
    assert s.dispatch(root, "tmp")["reader"]
    assert bundle.parent == root / "tmp/工作"
    assert s.agent_bundles(root) == {bundle: bid}
    assert s.expires_at(bundle) == now + 604800
    now += 500
    assert s.locate(root, bid) == bundle
    assert s.expires_at(bundle) == now + 604300
    assert s.touch_today(root, bundle) == bundle
    assert s.expires_at(bundle) == now + 604800
    assert not (root / bundle.name).is_symlink()
    with pytest.raises(ValueError):
        s.move(root, bid, "other", bundle.name)
    with pytest.raises(ValueError, match="README"):
        s.promote(root, bid)
    (bundle / "README.md").write_text("说明")
    (bundle / "article.html").write_text("正文")
    dest = s.promote(root, bid, "长期")
    assert dest == root / "agent/长期" / bundle.name
    assert (dest / "article.html").read_text() == "正文"
    assert s.locate(root, bid) == dest
    assert (root / dest.name).resolve() == dest
    assert s.expires_at(dest) is None
    with pytest.raises(ValueError):
        s.renew(root, dest)
    with pytest.raises(ValueError):
        s.promote(root, bid)


def test_temporary_collisions(root):
    bundle = s.create(root, "demo", "a", temporary=True)
    expiry = s.expires_at(bundle)
    bid = (bundle / ".outtray-id").read_text().strip()
    final = s.create(root, "demo", "a")
    (bundle / "README.md").symlink_to(final / ".outtray-id")
    with pytest.raises(ValueError, match="README"):
        s.promote(root, bid)
    (bundle / "README.md").unlink()
    (bundle / "README.md").write_text("说明")
    with pytest.raises(FileExistsError):
        s.promote(root, bid)
    with pytest.raises(ValueError):
        s.promote(root, bid, name="1900-01-01_wrong")
    assert s.expires_at(bundle) == expiry
    assert s.locate(root, bid) == bundle
    name = bundle.name[:11] + "new"
    assert s.promote(root, bid, name=name) == final.with_name(name)


def test_expiry_requires_local_registration(root, tmp_path):
    bundle = s.create(root, "demo", "example", temporary=True)
    copy = shutil.copytree(bundle, bundle.with_name(bundle.name + "-copy"))
    assert s.expires_at(copy) is None
    assert not s.agent_bundles(root)
    with pytest.raises(ValueError):
        s.renew(root, copy)
    bundle.rename(tmp_path / "old")
    copy.rename(bundle)
    assert s.expires_at(bundle) is None
    s.renew(root, bundle)
    assert s.expires_at(bundle)
    state = next((tmp_path / "state").rglob("expiry-*.json"))
    state.write_text("not json")
    assert s.expires_at(bundle) is None
    s.renew(root, bundle)
    marker = bundle / ".outtray-id"
    marker.symlink_to(marker.rename(tmp_path / "marker"))
    assert s.expires_at(bundle) is None
    with pytest.raises(ValueError):
        s.renew(root, bundle)
    (root / "tmp/alias").symlink_to(bundle.parent)
    with pytest.raises(ValueError):
        s.create(root, "alias", "bad", temporary=True)


@pytest.mark.skipif(not shutil.which("gio"), reason="requires gio trash")
def test_restore_does_not_repeat_expiry(root, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    bundle = s.create(root, "demo", "example", temporary=True)
    with monkeypatch.context() as env:
        env.setenv("PATH", "")
        with pytest.raises(OSError):
            s.trash(root, lambda: bundle)
        assert s.expires_at(bundle)
    s.trash(root, lambda: bundle)
    (tmp_path / "data/Trash/files" / bundle.name).rename(bundle)
    assert s.expires_at(bundle) is None
    s.renew(root, bundle)
    assert s.expires_at(bundle)
