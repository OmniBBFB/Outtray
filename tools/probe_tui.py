"""Exercise the installed Codex terminal with synthetic local SSE, no API keys."""

import json
import os
import pathlib
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pexpect
import pyte

answer = (
    "[Outtray probe](http://127.0.0.1:8766/open/"
    + "a" * 32
    + "/example.md) and [Browser probe](http://127.0.0.1:8766/r/guide)"
)


class Stub(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_error(404)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        message = dict(
            type="message",
            id="msg_01",
            role="assistant",
            content=[dict(type="output_text", text=answer)],
        )
        for event in [
            dict(type="response.created", response=dict(id="r1")),
            dict(type="response.output_item.done", item=message),
            dict(
                type="response.completed",
                response=dict(id="r1", status="completed", output=[message]),
            ),
        ]:
            self.wfile.write(
                (
                    "event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n"
                ).encode()
            )


with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (root / "config.toml").write_text(f'''model_provider="probe"
model="gpt-5.4"
check_for_update_on_startup=false
[model_providers.probe]
name="probe"
base_url="http://127.0.0.1:{server.server_port}/v1"
wire_api="responses"
[projects."{tmp}"]
trust_level="trusted"
''')
    env = dict(
        HOME=tmp,
        CODEX_HOME=tmp,
        PATH=tmp + ":" + os.environ["PATH"],
        TERM="xterm-kitty",
        LANG="C.UTF-8",
        COLORTERM="truecolor",
    )
    for name in ["xdg-open", "gio", "open"]:
        p = root / name
        p.write_text('#!/bin/sh\necho "$@" >> "$HOME/launch"\n')
        p.chmod(0o755)
    proc = pexpect.spawn(
        "codex",
        ["probe"],
        cwd=tmp,
        env=env,
        dimensions=(38, 125),
        encoding="utf8",
        codec_errors="replace",
    )
    screen = pyte.Screen(125, 38)
    stream = pyte.Stream(screen)
    raw = ""

    def pump(seconds):
        global raw
        end = time.time() + seconds
        while time.time() < end:
            try:
                s = proc.read_nonblocking(65536, timeout=0.1)
            except pexpect.TIMEOUT:
                continue
            except pexpect.EOF:
                break
            raw += s
            if "\x1b[6n" in s:
                proc.send("\x1b[1;1R")
            stream.feed(s)

    try:
        pump(4)
        print("\n".join(line.rstrip() for line in screen.display if line.strip()))
        print(
            "OSC targets:",
            [
                s.split("\x1b")[0][:100]
                for s in raw.split("\x1b]8;;")[1:]
                if s[:1].isalpha()
            ],
        )
        for token in ["Outtray probe", "Browser probe"]:
            for y, line in enumerate(screen.display, 1):
                if token in line:
                    x = line.index(token) + 2
                    proc.send(f"\x1b[<0;{x};{y}M\x1b[<0;{x};{y}m")
                    pump(0.5)
                    print(
                        token,
                        (root / "launch").read_text()
                        if (root / "launch").exists()
                        else "no opener",
                    )
                    break
    finally:
        proc.close(force=True)
        server.shutdown()
