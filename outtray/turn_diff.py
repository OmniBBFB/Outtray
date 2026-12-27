"""Read Codex's recorded file changes without looking at the working tree."""

import json
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse


@contextmanager
def history():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()

    def readonly(filename):
        return (home / filename).absolute().as_uri() + "?mode=ro"

    try:
        with closing(
            sqlite3.connect(readonly("thread_history_1.sqlite"), uri=True)
        ) as db:
            db.row_factory = sqlite3.Row
            db.execute("ATTACH DATABASE ? AS state", (readonly("state_5.sqlite"),))
            db.execute("PRAGMA query_only = ON")
            db.execute("BEGIN")
            yield db
    except (sqlite3.Error, ValueError) as exc:
        raise HTTPException(
            503, "无法读取本机 Codex 的会话历史，请检查 CODEX_HOME 和数据库版本。"
        ) from exc


def heading(text: str, fallback: str) -> str:
    text = re.sub(
        r"<(environment_context|INSTRUCTIONS|instructions|turn_aborted)>.*?</\1>",
        "",
        text,
        flags=re.DOTALL,
    )
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith(("<", "# AGENTS.md", "# Context from my IDE")):
            return line[:72] + ("…" if len(line) > 72 else "")
    return fallback


def thread_meta(row):
    return {
        "id": row["id"],
        "title": heading(row["name"] or row["title"] or "", "未命名会话"),
        "cwd": row["cwd"],
    }


def threads(db):
    rows = db.execute("""
        WITH edits AS (
            SELECT COALESCE(t.root_turn_id, t.turn_id) AS owner,
                   MAX(i.created_at_ms) AS last_ms
            FROM thread_items i JOIN thread_turns t USING(thread_id, turn_id)
            WHERE i.item_type = 'fileChange' AND json_valid(i.item_json)
              AND json_extract(i.item_json, '$.status') = 'completed'
              AND json_array_length(i.item_json, '$.changes') > 0
            GROUP BY owner
        )
        SELECT s.id, s.name, s.title, s.cwd, MAX(e.last_ms) / 1000 AS updated_at
        FROM edits e JOIN thread_turns r ON r.turn_id = e.owner
        JOIN state.threads s ON s.id = r.thread_id
        GROUP BY s.id ORDER BY MAX(e.last_ms) DESC, s.id
    """)
    return [dict(thread_meta(row), updated_at=row["updated_at"]) for row in rows]


def turn_title(item, no):
    content = json.loads(item)["content"] if item else []
    texts = (part["text"] for part in content if part.get("type") == "text")
    return heading("\n".join(texts), f"第 {no} 轮")


def relative(path, cwd):
    if not path:
        return ""
    try:
        return str(Path(path).relative_to(cwd))
    except ValueError:
        return path


def turn_diff(db, thread_id):
    row = db.execute(
        "SELECT id, name, title, cwd FROM state.threads WHERE id = ?", (thread_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "未找到这条 Codex 会话。")
    meta = thread_meta(row)
    rows = db.execute(
        """
        WITH numbered AS (
            SELECT thread_id, turn_id, status, started_at, first_user_item_id,
                   ROW_NUMBER() OVER (ORDER BY rollout_ordinal) AS no
            FROM thread_turns WHERE thread_id = ?
        )
        SELECT r.turn_id, r.no, r.status, r.started_at, t.thread_id,
               i.created_at_ms, i.item_json, u.item_json AS prompt, s.agent_nickname
        FROM numbered r
        JOIN thread_turns t ON COALESCE(t.root_turn_id, t.turn_id) = r.turn_id
        -- Keep SQLite on the per-turn index instead of scanning every session item.
        CROSS JOIN thread_items i ON i.thread_id = t.thread_id AND i.turn_id = t.turn_id
        LEFT JOIN state.threads s ON s.id = t.thread_id
        LEFT JOIN thread_items u ON u.thread_id = r.thread_id AND u.turn_id = r.turn_id
            AND u.item_id = r.first_user_item_id AND u.item_type = 'userMessage'
        WHERE i.item_type = 'fileChange' AND json_valid(i.item_json)
          AND json_extract(i.item_json, '$.status') = 'completed'
        ORDER BY r.no DESC, i.created_at_ms, i.rollout_ordinal
    """,
        (thread_id,),
    )
    turns = {}
    for item in rows:
        source = (
            "" if item["thread_id"] == thread_id else item["agent_nickname"] or "子代理"
        )
        for change in json.loads(item["item_json"]).get("changes") or []:
            kind = change["kind"]
            if kind["type"] not in {"add", "delete", "update"}:
                continue
            key = item["turn_id"]
            if key not in turns:
                turns[key] = {
                    "id": key,
                    "no": item["no"],
                    "title": turn_title(item["prompt"], item["no"]),
                    "time": item["started_at"] or item["created_at_ms"] // 1000,
                    "status": item["status"],
                    "changes": [],
                }
            turns[key]["changes"].append(
                {
                    "path": relative(change["path"], meta["cwd"]),
                    "kind": kind["type"],
                    "move_path": relative(kind.get("move_path"), meta["cwd"]),
                    "diff": change["diff"],
                    "source": source,
                }
            )
    return dict(meta, turns=list(turns.values()))


def register(app: FastAPI, ui: Path):
    @app.get("/diff")
    @app.get("/diff/{thread_id}")
    def diff_page():
        return HTMLResponse((ui / "diff.html").read_bytes())

    @app.get("/api/diff/threads")
    def diff_threads():
        with history() as db:
            return {"threads": threads(db)}

    @app.get("/api/diff/threads/{thread_id}")
    def diff_thread(thread_id: str):
        with history() as db:
            return turn_diff(db, thread_id)
