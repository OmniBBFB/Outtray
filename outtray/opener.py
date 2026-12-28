"""Dispatch a managed bundle path, never a command supplied by a URL."""

import re
import subprocess
from pathlib import Path
from urllib.parse import quote, unquote

_BROWSER = {".html", ".htm", ".pdf", ".svg"}
_NVIM = set(
    """
.md .mdx .markdown .txt .rst .org .tex .py .pyi .ts .tsx .js .jsx .mjs .cjs
.c .cpp .cc .cxx .h .hpp .rs .go .rb .java .kt .swift .scala .lua .vim .sh
.bash .zsh .fish .sql .css .scss .less .vue .svelte .toml .yaml .yml .ini
.conf .xml .php .cs .fs .ex .exs .hs .r .jl .pl .dart .zig .proto .cmake
.diff .patch .dockerfile .gradle .ps1
""".split()
)
BASE = "http://127.0.0.1:8766"
PREVIEW_BASE = "http://127.0.0.1:8767"
PORTABLE_HOST = "127.0.0.1:28766"
_PORTABLE_ORIGINS = {
    BASE: "http://" + PORTABLE_HOST,
    PREVIEW_BASE: "http://127.0.0.1:28767",
}
OPEN_PREFIX = BASE + "/open/"
_URL = re.compile(
    re.escape(OPEN_PREFIX) + r"([a-f0-9]{32})/((?:[a-zA-Z0-9._~/-]|%[a-fA-F0-9]{2})*)"
)


def portable_url(url: str) -> str:
    for local, portable in _PORTABLE_ORIGINS.items():
        if url.startswith(local + "/"):
            return portable + url.removeprefix(local)
    raise ValueError("无效的 Outtray 地址")


def kind(path: Path) -> str:
    if path.is_dir():
        return "terminal"
    if path.suffix.lower() in _BROWSER:
        return "browser"
    if path.suffix.lower() in _NVIM or path.name in {
        "Makefile",
        "Dockerfile",
        "CMakeLists.txt",
    }:
        return "nvim"
    return "terminal"


def _check_relative(relative: str) -> None:
    for part in relative.split("/") if relative else ():
        if not part or part.startswith(".") or "\\" in part or not part.isprintable():
            raise ValueError("路径含有隐藏项、空段、反斜杠或控制字符")


def resolve_url(root: Path, url: str) -> Path:
    from .storage import locate

    match = _URL.fullmatch(url)
    if not match or "%2f" in url.lower():
        raise ValueError("无效的 Outtray 地址")
    bundle_id, encoded = match.groups()
    relative = unquote(encoded, errors="strict")
    _check_relative(relative)
    bundle = locate(root, bundle_id)
    agent = root.resolve()
    if not bundle.is_relative_to(agent) or bundle.resolve(strict=True) != bundle:
        raise ValueError("无效的产物包路径")
    _check_relative(bundle.relative_to(agent).as_posix())
    path = bundle / relative
    if path.resolve(strict=True) != path or not (path.is_file() or path.is_dir()):
        raise ValueError("不允许符号链接或特殊文件")
    return path


def make_url(root: Path, path: Path) -> str:
    # Accept the daily shortcut as input, but never encode it in a durable link.
    target = path.resolve(strict=True)
    parts = target.relative_to(root.resolve()).parts
    if len(parts) < 3:
        raise ValueError("目标不是产物包")
    bundle = root.resolve().joinpath(*parts[:3])
    marker = bundle / ".outtray-id"
    if marker.is_symlink() or not marker.is_file() or marker.stat().st_size > 34:
        raise ValueError("无效的产物包标识")
    bundle_id = marker.read_text(encoding="ascii").strip()
    relative = "/".join(parts[3:])
    url = f"{OPEN_PREFIX}{bundle_id}/{quote(relative)}"
    if resolve_url(root, url) != target:
        raise ValueError("产物路径与登记位置不一致")
    return url


def browser_url(root: Path, path: Path) -> str:
    target = resolve_url(root, make_url(root, path))
    if kind(target) != "browser":
        raise ValueError("此产物未指定浏览器打开")
    return PREVIEW_BASE + "/" + quote(target.relative_to(root.resolve()).as_posix())


def launch(root: Path, url: str, dry_run: bool = False) -> list[str]:
    target = resolve_url(root, url)
    mode = kind(target)
    directory = target if target.is_dir() else target.parent
    if mode == "browser":
        argv = ["xdg-open", browser_url(root, target)]
    else:
        argv = [
            "xdg-terminal-exec",
            f"--dir={directory}",
            f"--title=Outtray · {target.name}",
        ]
        if mode == "nvim":
            argv.extend(
                [
                    "--",
                    "nvim",
                    "-i",
                    "NONE",
                    "--cmd",
                    "set nomodeline noexrc",
                    "--",
                    str(target),
                ]
            )
    if not dry_run:
        subprocess.Popen(argv, cwd=directory, start_new_session=True)
    return argv
