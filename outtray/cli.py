"""Outtray user and desktop entry point."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from . import opener, storage
from .opener import BASE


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


def reader_roots(root: Path) -> list[Path]:
    return [root / h["root"] for h in storage.handlers(root) if h["reader"]]


def application(root: Path, data: Path):
    from fastapi import HTTPException, Request
    from fastapi.responses import RedirectResponse, Response

    from .reader import create_app

    app = create_app(root, data, reader_roots(root))

    @app.get("/open/{identifier}/{relative:path}")
    def preview(request: Request):
        try:
            url = BASE + request.scope["raw_path"].decode("ascii")
            if request.scope["query_string"]:
                raise ValueError("Unexpected query")
            path = opener.resolve_url(root, url)
            if opener.kind(path) != "browser":
                return Response(status_code=204)
            destination = link(root, path)
            if destination.startswith(BASE + "/r/"):
                return RedirectResponse(destination)
            return RedirectResponse(opener.browser_url(root, path))
        except (OSError, ValueError):
            raise HTTPException(404, "找不到该产物，或链接不符合收纳协议") from None

    return app


def main():
    parser = argparse.ArgumentParser(prog="outtray", description="Agent 产物分发与阅读")
    parser.add_argument("--root", type=Path, default=Path.home() / "outputs")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, fields in {
        "create": "workspace slug",
        "move": "identifier workspace name",
        "locate": "identifier",
        "touch": "path",
        "clean": "",
        "link": "path",
        "check": "path",
        "handlers": "",
        "serve": "",
        "setup-lan": "address",
        "serve-lan": "",
    }.items():
        sub = commands.add_parser(name)
        for field in fields.split():
            sub.add_argument(field, type=Path if field == "path" else str)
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

            data = (
                Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
                / "outtray"
            )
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
            value = storage.create(root, a.workspace, a.slug)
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
            value = link(root, a.path)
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
    except (ValueError, OSError) as exc:
        sys.exit(f"outtray: {exc}")
