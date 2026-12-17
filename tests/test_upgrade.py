from install import install as installer


def test_legacy_handler_removal(tmp_path, monkeypatch):
    monkeypatch.setattr(installer, "HOME", tmp_path)
    monkeypatch.setattr(installer, "BACKUP", tmp_path / "backup")
    monkeypatch.setattr(installer.shutil, "which", lambda name: None)
    desktop = tmp_path / ".local/share/applications/outtray.desktop"
    desktop.parent.mkdir(parents=True)
    config = tmp_path / ".config/mimeapps.list"
    config.parent.mkdir()
    kept = "[Default Applications]\nx-scheme-handler/http=browser.desktop\n"
    config.write_text(kept + "x-scheme-handler/outtray=outtray.desktop\n")
    desktop.write_text("Exec=another-program\n")
    installer.retire_legacy_handler()
    assert desktop.exists() and "outtray" in config.read_text()
    desktop.write_text(
        f'Exec="{installer.BIN}" open %u\nMimeType=x-scheme-handler/outtray;\n'
    )
    installer.retire_legacy_handler()
    installer.retire_legacy_handler()
    assert not desktop.exists() and config.read_text() == kept
    assert (installer.BACKUP / ".local/share/applications/outtray.desktop").is_file()
