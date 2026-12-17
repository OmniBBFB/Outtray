import pytest

from tools.archive_legacy import migrate


def test_migration(tmp_path):
    original = tmp_path / "documents"
    original.mkdir()
    asset = original / "asset"
    asset.write_text("hello")
    migrate(tmp_path)
    assert asset.is_file()
    migrate(tmp_path, apply=True)
    assert (tmp_path / "archive/documents/asset").read_text() == "hello"
    original.mkdir()
    with pytest.raises(ValueError):
        migrate(tmp_path, apply=True, restore=True)
    original.rmdir()
    migrate(tmp_path, apply=True, restore=True)
    assert asset.read_text() == "hello"


def test_relative_links(tmp_path):
    root = tmp_path / "outputs"
    d = root / "materials"
    d.mkdir(parents=True)
    (tmp_path / "project").touch()
    (d / "source").symlink_to("../../project")
    (d / "internal").symlink_to("source")
    migrate(root, apply=True)
    assert (root / "archive/materials/internal").resolve(
        strict=True
    ) == tmp_path / "project"
    migrate(root, apply=True, restore=True)
    assert (d / "source").readlink().as_posix() == "../../project"
