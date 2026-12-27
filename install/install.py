"""Install the checked-out version for the current Linux user. No archive moves."""

import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
HOME = Path.home()
BIN = HOME / ".local/bin/outtray"
BACKUP = (
    HOME / ".local/state/outtray/install" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
)


def put(path, text, mode=0o644):
    if path.is_symlink():
        raise ValueError(f"Refusing to replace symlink {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text() == text:
            return
        saved = BACKUP / path.relative_to(HOME)
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, saved)
    tmp = path.with_name(f".{path.name}.{os.getpid()}")
    tmp.write_text(text)
    tmp.chmod(mode)
    tmp.replace(path)


def retire_legacy_handler():
    desktop = HOME / ".local/share/applications/outtray.desktop"
    if desktop.is_symlink() or not desktop.is_file():
        return
    lines = desktop.read_text().splitlines()
    if (
        f'Exec="{BIN}" open %u' not in lines
        or "MimeType=x-scheme-handler/outtray;" not in lines
    ):
        return
    for path in (HOME / ".config/mimeapps.list", desktop.parent / "mimeapps.list"):
        if not path.is_file() or path.is_symlink():
            continue
        text = path.read_text()
        kept = [
            line
            for line in text.splitlines(keepends=True)
            if line.strip().rstrip(";") != "x-scheme-handler/outtray=outtray.desktop"
        ]
        if "".join(kept) != text:
            put(path, "".join(kept), path.stat().st_mode & 0o777)
    dest = BACKUP / desktop.relative_to(HOME)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(desktop, dest)
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(desktop.parent)], check=True)


def install():
    for cmd in ("xdg-terminal-exec", "xdg-open", "nvim", "uv", "systemctl"):
        if not shutil.which(cmd):
            sys.exit(f"Missing {cmd}")
    units = HOME / ".config/systemd/user"
    if (
        not (units / "outputs-preview.service").exists()
        and not (HOME / ".cargo/bin/dufs").is_file()
    ):
        sys.exit("Install dufs in ~/.cargo/bin first")
    subprocess.run(["uv", "sync", "--frozen"], cwd=SRC, check=True)
    BACKUP.mkdir(mode=0o700, parents=True)
    print("Backup:", BACKUP, flush=True)
    put(
        BIN,
        f"""#!{SRC}/.venv/bin/python -I
import sys, runpy
sys.path.insert(0, {str(SRC)!r})
runpy.run_module("outtray.cli", run_name="__main__")
""",
        0o755,
    )
    retire_legacy_handler()
    if shutil.which("kitty"):
        subprocess.run(
            [sys.executable, str(SRC / "install/kitty_links.py")], check=True
        )
    cfg = HOME / ".config/outtray/handlers.toml"
    if not cfg.exists():
        put(cfg, (SRC / "install/handlers.toml").read_text())
    for file in (SRC / "install").glob("*.service"):
        if file.name != "outputs-preview.service" or not (units / file.name).exists():
            put(units / file.name, file.read_text())
    for file in (SRC / "install").glob("*.socket"):
        put(units / file.name, file.read_text())
    put(
        units / "outtray-clean.timer", (SRC / "install/outtray-clean.timer").read_text()
    )
    root = HOME / "outputs"
    (root / "agent").mkdir(exist_ok=True, parents=True)
    skill = HOME / ".codex/skills/outtray"
    for file in ("skill/SKILL.md", "skill/template.html", "docs/reader.md"):
        put(skill / Path(file).name, (SRC / file).read_text())
    put(root / "CONTRACT.md", (SRC / "skill/CONTRACT.md").read_text())
    start, end = "<!-- OUTPUTS_START -->", "<!-- OUTPUTS_END -->"
    block = f"""{start}
## Agent outputs

保存独立文档、材料、报告或临时 MVP，或更新、移动、交付已有产物前，使用 Outtray Skill（`~/.codex/skills/outtray/SKILL.md`）并读取 `~/outputs/CONTRACT.md`。按工作流分发，默认使用 `~/outputs/`。主要交付链接用 `outtray link`，避免侧栏。用户指定路径和已有文件位置优先，项目正式文档和代码遵循项目约定，归属不确定时先询问。
{end}"""
    for path in (HOME / ".codex/AGENTS.md", root / "AGENTS.md"):
        text = path.read_text() if path.exists() else ""
        if start in text and end in text:
            text = (
                text[: text.index(start)] + block + text[text.index(end) + len(end) :]
            )
        else:
            if path.parent == root:
                text = text.replace("OUTPUTS-CONTRACT.md", "CONTRACT.md")
            text = block + "\n\n" + text
        put(path, text)
    old = HOME / ".codex/skills/output-management/SKILL.md"
    if old.exists() and (root / "OUTPUTS-CONTRACT.md").exists():
        put(
            old,
            """---
name: output-management
description: 兼容旧会话中的 output-management 调用，按照 Outtray 新协议执行。
---
先读 `~/.codex/skills/outtray/SKILL.md` 和 `~/outputs/CONTRACT.md`，按 Outtray 工作流执行。
""",
        )
        put(
            root / "OUTPUTS-CONTRACT.md",
            "# 收纳协议已迁移\n\n请遵循 [Outtray 收纳协议](CONTRACT.md)。\n",
        )
    system = ["systemctl", "--user"]
    subprocess.run([*system, "daemon-reload"], check=True)
    subprocess.run(
        [
            *system,
            "enable",
            "--now",
            "outputs-preview.service",
            "outtray.service",
            "outtray-clean.timer",
        ],
        check=True,
    )
    subprocess.run([*system, "restart", "outtray.service"], check=True)
    subprocess.run([*system, "try-restart", "outtray-lan.service"], check=True)


if __name__ == "__main__":
    install()
