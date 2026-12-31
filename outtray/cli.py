"""Outtray user and desktop entry point."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlencode

from . import opener, storage
from .opener import BASE


def diff_link(thread_id: str | None, turn_id: str | None = None) -> str:
    if turn_id is not None and (not thread_id or not turn_id.strip()):
        raise ValueError("--turn 需要会话 ID 和轮次 ID")
    if thread_id is None:
        return BASE + "/diff"
    try:
        url = f"{BASE}/diff/{uuid.UUID(thread_id)}"
    except ValueError:
        raise ValueError("需要完整的 Codex 会话 ID") from None
    if turn_id is not None:
        url += "?" + urlencode({"turn": turn_id})
    return url


def link(root: Path, path: Path) -> str:
    from .reader import report_id

    is_link = path.is_symlink()
    path = path.resolve(strict=True)
    handler = storage.dispatch(root, path=path)
    if any(part.startswith(".") for part in path.relative_to(root).parts):
        raise ValueError("隐藏文件不参与交付")
    if (
        handler["reader"]
        and path.parent == root / "mebrew"
        and path.name in ("daily", "weekly", "workdays")
        and not is_link
        and path.is_dir()
    ):
        shelf = "weekly" if path.name == "weekly" else "calendar"
        return f"{BASE}/?shelf={shelf}"
    if handler["reader"] and (key := report_id(path)):
        return f"{BASE}/r/{key}"
    return opener.make_url(root, path)


def data_home() -> Path:
    return Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "outtray"


def reader_roots(root: Path) -> list[Path]:
    return [root / h["root"] for h in storage.handlers(root) if h["reader"]]


def application(root: Path, data: Path):
    from fastapi import HTTPException, Request
    from fastapi.responses import PlainTextResponse, RedirectResponse, Response

    from .reader import create_app

    app = create_app(root, data, reader_roots(root))

    @app.get("/open/{identifier}/{relative:path}")
    def preview(request: Request):
        try:
            url = BASE + request.scope["raw_path"].decode("ascii")
            if request.scope["query_string"]:
                raise ValueError("Unexpected query")
            path = opener.resolve_url(root, url)
            portable = request.headers.get("host") == opener.PORTABLE_HOST
            if opener.kind(path) != "browser":
                if portable:
                    return PlainTextResponse(
                        "此文件或目录只能在工作机打开，浏览器无法预览。\n"
                        "请在工作机的 Kitty 中点击原始链接，或将链接端口改为 8766，"
                        "在工作机执行 outtray open '修改后的链接'。"
                    )
                return Response(status_code=204)
            destination = link(root, path)
            if not destination.startswith(BASE + "/r/"):
                destination = opener.browser_url(root, path)
            if portable:
                destination = opener.portable_url(destination)
            return RedirectResponse(destination)
        except (OSError, ValueError):
            raise HTTPException(404, "找不到该产物，或链接不符合收纳协议") from None

    return app


def main():
    parser = argparse.ArgumentParser(prog="outtray", description="Agent 产物分发与阅读")
    parser.add_argument("--root", type=Path, default=Path.home() / "outputs")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, fields in {
        "renew": "path",
        "move": "identifier workspace name",
        "locate": "identifier",
        "touch": "path",
        "clean": "",
        "check": "path",
        "handlers": "",
        "serve": "",
        "setup-lan": "address",
        "serve-lan": "",
    }.items():
        sub = commands.add_parser(name)
        for field in fields.split():
            sub.add_argument(field, type=Path if field == "path" else str)
    create = commands.add_parser("create", help="创建临时交付包，默认保留 7 天")
    create.add_argument("workspace")
    create.add_argument("slug")
    create.add_argument(
        "--formal", action="store_true", help="创建长期保留的正式交付包"
    )
    promote = commands.add_parser("promote", help="补齐 README 后将临时包转正")
    promote.add_argument("identifier", help="临时包的 .outtray-id")
    promote.add_argument("--workspace")
    promote.add_argument("--name", help="含原创建日期的新目录名")
    expiry = commands.add_parser("expire", help="将已登记的到期临时包移入系统回收站")
    expiry.add_argument("--dry-run", action="store_true", help="仅列出可回收目录")
    links = commands.add_parser("link")
    links.add_argument("path", nargs="?", help="文件路径，使用 --diff 时可指定会话 ID")
    links.add_argument("--diff", action="store_true", help="本机 Codex 按轮 Diff")
    links.add_argument("--turn", help="与 --diff 会话 ID 一起使用，指定完整轮次 ID")
    links.add_argument(
        "--portable", action="store_true", help="Windows 转发和工作机通用的回环地址"
    )
    sub = commands.add_parser("dispatch")
    sub.add_argument("workflow", nargs="?", default="agent")
    sub.add_argument("--path", type=Path)
    sub = commands.add_parser("open")
    sub.add_argument("--dry-run", action="store_true")
    sub.add_argument("target")
    a = parser.parse_args()
    root = a.root.resolve()
    match a.command:
        case "setup-lan":
            from .lan_config import setup

            setup(a.address)
            return
        case "serve" | "serve-lan":
            import uvicorn

            data = data_home()
            if a.command == "serve-lan":
                from .lan import LanAccess
                from .lan_config import PORT, load
                from .reader import create_app

                config = load()
                lan = LanAccess(f"{config.address}:{PORT}", config.verify)
                uvicorn.run(
                    create_app(root, data, reader_roots(root), lan=lan),
                    host=config.address,
                    port=PORT,
                    ssl_certfile=config.cert,
                    ssl_keyfile=config.key,
                    proxy_headers=False,
                    access_log=False,
                )
            else:
                uvicorn.run(
                    application(root, data),
                    host="127.0.0.1",
                    port=8766,
                    access_log=False,
                )
            return
        case "create":
            value = storage.create(root, a.workspace, a.slug, temporary=not a.formal)
        case "renew":
            value = storage.renew(root, a.path)
        case "promote":
            value = storage.promote(root, a.identifier, a.workspace, a.name)
        case "expire":
            from .expiry import expire

            value = expire(root, reader_roots(root), data_home(), dry_run=a.dry_run)
        case "move":
            value = storage.move(root, a.identifier, a.workspace, a.name)
        case "locate":
            value = storage.locate(root, a.identifier)
        case "touch":
            value = storage.touch_today(root, a.path)
        case "clean":
            value = storage.clean_today(root)
        case "dispatch":
            value = storage.dispatch(root, a.workflow, a.path)
        case "handlers":
            value = storage.handlers(root)
        case "link":
            if a.diff:
                try:
                    value = diff_link(a.path, a.turn)
                except ValueError as exc:
                    links.error(str(exc))
            elif a.turn is not None:
                links.error("--turn 需要 --diff 会话 ID")
            elif a.path:
                value = link(root, Path(a.path))
            else:
                links.error("请指定文件或 --diff")
            if a.portable:
                value = opener.portable_url(value)
        case "check":
            from .reader import report_id

            value = report_id(a.path)
            if not value:
                raise ValueError(
                    "报告未通过 Reader 契约校验，请检查 UTF-8、title、meta、article 与 section id"
                )
        case "open":
            if "://" in a.target or a.target.lower().startswith(("http:", "https:")):
                path = opener.resolve_url(root, a.target)
            else:
                path = Path(a.target).resolve(strict=True)
            url = link(root, path) if opener.kind(path) == "browser" else None
            if url and url.startswith(BASE + "/r/"):
                value = ["xdg-open", url]
                if not a.dry_run:
                    subprocess.Popen(value, start_new_session=True)
            else:
                value = opener.launch(root, opener.make_url(root, path), a.dry_run)
    print(
        value
        if isinstance(value, (Path, str))
        else json.dumps(value, ensure_ascii=False, default=str)
    )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(f"outtray: {exc}")
