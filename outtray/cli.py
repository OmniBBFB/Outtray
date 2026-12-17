"""Outtray user and desktop entry point."""

import argparse
import html
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

from . import opener, storage

BASE = "http://127.0.0.1:8766"
OPEN_PREFIX = BASE + "/open/"


def link(root: Path, path: Path) -> str:
    from .reader import report_id

    path = path.resolve(strict=True)
    handler = storage.dispatch(root, path=path)
    if any(part.startswith(".") for part in path.relative_to(root).parts):
        raise ValueError("隐藏文件不参与交付")
    if handler["reader"] and (key := report_id(path)):
        return f"{BASE}/r/{key}"
    uri = opener.make_uri(root, path)
    return OPEN_PREFIX + uri.removeprefix("outtray://bundle/")


def application(root: Path, data: Path):
    from fastapi import HTTPException
    from fastapi.responses import HTMLResponse, RedirectResponse

    from .reader import create_app

    roots = [root / h["root"] for h in storage.handlers(root) if h["reader"]]
    app = create_app(root, data, roots)

    @app.get("/open/{identifier}/{relative:path}")
    def handoff(identifier: str, relative: str):
        uri = f"outtray://bundle/{identifier}/{quote(relative)}"
        try:
            path = opener.resolve_uri(root, uri)
            mode = opener.kind(path)
            if mode == "browser":
                url = link(root, path)
                if url.startswith(BASE + "/r/"):
                    return RedirectResponse(url)
                return RedirectResponse(opener.browser_url(root, path))
        except (OSError, ValueError):
            raise HTTPException(404, "找不到该产物，或链接不符合收纳协议") from None
        label = "使用 Neovim 编辑" if mode == "nvim" else "在终端中打开目录"
        return HTMLResponse(f"""<!doctype html><html lang="zh-CN"><meta charset=utf-8>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Outtray · {html.escape(path.name)}</title>
<link rel="stylesheet" href="/handoff.css">
<main><small>OUTTRAY　/　工作机</small><h1>{html.escape(path.name)}</h1>
<p>{html.escape(str(path.relative_to(root)))}</p>
<a href="{html.escape(uri)}">{label} ↗</a>
<p>如浏览器未识别协议，可在工作机终端运行</p>
<code>outtray open '{html.escape(uri)}'</code></main></html>""")

    @app.get("/handoff.css")
    def style():
        from fastapi.responses import Response

        return Response(
            """body{font:16px/1.6 system-ui;color:#203638;background:#f6f5ef}
main{max-width:38rem;margin:12vh auto;padding:2rem;overflow-wrap:anywhere}
small{font-weight:bold;letter-spacing:.15em;color:#276554}
a{display:inline-block;background:#15594d;color:white;border-radius:.5rem;
padding:.75rem 1.3rem;text-decoration:none;margin:1.4rem 0}
p{color:#556765}code{display:block;background:#e7ede7;padding:1rem}""",
            media_type="text/css",
        )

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
        "uri": "path",
        "link": "path",
        "check": "path",
        "handlers": "",
        "serve": "",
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
        case "serve":
            import uvicorn

            data = (
                Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
                / "outtray"
            )
            uvicorn.run(
                application(root, data), host="127.0.0.1", port=8766, access_log=False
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
        case "uri":
            value = opener.make_uri(root, a.path)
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
            if a.target.startswith(OPEN_PREFIX):
                uri = "outtray://bundle/" + a.target.removeprefix(OPEN_PREFIX)
                path = opener.resolve_uri(root, uri)
            elif a.target.lower().startswith(("http:", "https:")):
                raise ValueError("仅支持本机 Outtray 交付链接")
            elif a.target.startswith("outtray:"):
                path = opener.resolve_uri(root, a.target)
            else:
                path = Path(a.target).resolve(strict=True)
            url = link(root, path) if opener.kind(path) == "browser" else None
            if url and url.startswith(BASE + "/r/"):
                value = ["xdg-open", url]
                if not a.dry_run:
                    subprocess.Popen(value, start_new_session=True)
            else:
                value = opener.launch(root, opener.make_uri(root, path), a.dry_run)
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
