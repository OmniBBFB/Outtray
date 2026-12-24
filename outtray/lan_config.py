import getpass
import hashlib
import json
import os
import secrets
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from .lan import PASSWORD_BYTES, private_ipv4

PORT = 8766


def directory() -> Path:
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "outtray/lan"


def checked_address(address: str) -> str:
    if not isinstance(address, str) or not private_ipv4(address):
        raise ValueError("请指定工作机的内网 IPv4 地址")
    return address


def derive(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


@dataclass(frozen=True)
class LanConfig:
    address: str
    cert: Path
    key: Path
    salt: bytes = field(repr=False)
    digest: bytes = field(repr=False)

    def verify(self, password: str) -> bool:
        return secrets.compare_digest(derive(password, self.salt), self.digest)


def load() -> LanConfig:
    folder = directory()
    values = json.loads((folder / "access.json").read_text())
    return LanConfig(
        checked_address(values["address"]),
        folder / "cert.pem",
        folder / "key.pem",
        bytes.fromhex(values["salt"]),
        bytes.fromhex(values["digest"]),
    )


def reuse_certificate(folder: Path, address: str) -> bool:
    if not (folder / "access.json").is_file():
        return False
    config = load()
    if (
        config.address != address
        or not config.cert.is_file()
        or not config.key.is_file()
    ):
        return False
    result = subprocess.run(
        ["openssl", "x509", "-in", config.cert, "-noout", "-checkend", str(30 * 86400)],
        stdout=subprocess.DEVNULL,
    )
    return result.returncode == 0


def setup(address: str) -> None:
    checked_address(address)
    password = getpass.getpass("Reader 局域网密码：")
    if not password.strip() or len(password.encode()) > PASSWORD_BYTES:
        raise ValueError(f"请输入非空密码，UTF-8 编码最多 {PASSWORD_BYTES} 字节")
    if password != getpass.getpass("再次输入密码："):
        raise ValueError("两次密码不一致")

    folder = directory()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    salt = secrets.token_bytes(16)
    values = {
        "address": address,
        "salt": salt.hex(),
        "digest": derive(password, salt).hex(),
    }
    with TemporaryDirectory(dir=folder) as tmp:
        pending = Path(tmp)
        if not reuse_certificate(folder, address):
            subprocess.run(
                [
                    "openssl",
                    "req",
                    "-x509",
                    "-nodes",
                    "-days",
                    "365",
                    "-newkey",
                    "ec",
                    "-pkeyopt",
                    "ec_paramgen_curve:prime256v1",
                    "-subj",
                    "/CN=Outtray Reader",
                    "-addext",
                    f"subjectAltName=IP:{address}",
                    "-addext",
                    "basicConstraints=critical,CA:FALSE",
                    "-addext",
                    "extendedKeyUsage=serverAuth",
                    "-keyout",
                    pending / "key.pem",
                    "-out",
                    pending / "cert.pem",
                ],
                check=True,
            )
        (pending / "access.json").write_text(json.dumps(values))
        for path in pending.iterdir():
            path.chmod(0o600)
            path.replace(folder / path.name)
    print(f"https://{address}:{PORT}/", flush=True)
    subprocess.run(
        [
            "openssl",
            "x509",
            "-in",
            folder / "cert.pem",
            "-noout",
            "-sha256",
            "-fingerprint",
        ],
        check=True,
    )
