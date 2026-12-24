import ssl
import sys

import pytest

from outtray.cli import main


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["outtray", "setup-lan", "192.168.20.5"])
    return tmp_path / "outtray/lan"


def test_setup_and_rotate_password(settings, monkeypatch, capsys):
    from outtray.lan_config import load

    for password in ("001234", "新的测试密码"):
        monkeypatch.setattr("getpass.getpass", lambda prompt: password)
        main()
        output = capsys.readouterr().out
        assert "https://192.168.20.5:8766/" in output
        assert password not in output
        assert settings.stat().st_mode & 0o077 == 0
        for path in settings.iterdir():
            assert path.stat().st_mode & 0o077 == 0
            assert password.encode() not in path.read_bytes()
        config = load()
        assert config.address == "192.168.20.5"
        assert config.verify(password)
        assert not config.verify("1234")
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(config.cert, config.key)
        if password == "001234":
            certificate = config.cert.read_bytes()
        else:
            assert not config.verify("001234")
            assert config.cert.read_bytes() == certificate


@pytest.mark.parametrize("passwords", [("", ""), ("a", "b"), ("界" * 86,) * 2])
def test_setup_rejects_invalid_password(settings, monkeypatch, passwords):
    answers = iter(passwords)
    monkeypatch.setattr("getpass.getpass", lambda prompt: next(answers))
    with pytest.raises(ValueError):
        main()
    assert not settings.exists()


def test_lan_cannot_start_unconfigured(settings, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["outtray", "serve-lan"])
    with pytest.raises(FileNotFoundError):
        main()
