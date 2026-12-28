import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from outtray import reader
from outtray.lan import LanAccess

API = "/api/diff/threads"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    with TestClient(
        reader.create_app(tmp_path, tmp_path / "reader", []),
        base_url="http://127.0.0.1:8766",
    ) as client:
        yield client


@pytest.fixture
def codex(tmp_path):
    with closing(sqlite3.connect(tmp_path / "state_5.sqlite")) as db:
        db.executescript("""
            CREATE TABLE threads(id TEXT, name TEXT, title TEXT, cwd TEXT, agent_nickname TEXT);
            INSERT INTO threads VALUES
                ('root', '示例', '原名', '/repo', NULL),
                ('worker', NULL, '子任务', '/repo', 'Lily'),
                ('other', NULL, '另一会话', '/home', NULL),
                ('failed', NULL, '无补丁记录', '/home', NULL);
        """)
    with closing(sqlite3.connect(tmp_path / "thread_history_1.sqlite")) as db:
        db.executescript("""
            CREATE TABLE thread_turns(thread_id TEXT, turn_id TEXT, root_turn_id TEXT,
                rollout_ordinal INTEGER, status TEXT, started_at INTEGER, first_user_item_id TEXT);
            CREATE TABLE thread_items(thread_id TEXT, turn_id TEXT, item_id TEXT,
                rollout_ordinal INTEGER, created_at_ms INTEGER, item_json TEXT, item_type TEXT);
            INSERT INTO thread_turns VALUES
                ('root','a',NULL,0,'completed',100,NULL),
                ('root','b',NULL,4,'completed',110,NULL),
                ('root','c','c',8,'inProgress',120,'prompt'),
                ('worker','w','c',0,'completed',125,NULL),
                ('other','x','x',0,'completed',126,NULL),
                ('failed','y','y',0,'failed',300,NULL);
        """)

        def put(thread, turn, ms, obj, item_type="fileChange"):
            db.execute(
                "INSERT INTO thread_items VALUES (?,?,?,?,?,?,?)",
                (
                    thread,
                    turn,
                    "prompt" if item_type == "userMessage" else str(ms),
                    ms,
                    ms,
                    json.dumps(obj),
                    item_type,
                ),
            )

        def patch(kind, text, move=None, status="completed"):
            return {
                "status": status,
                "changes": [
                    {
                        "path": "/repo/src/a.go",
                        "diff": text,
                        "kind": {"type": kind, "move_path": move},
                    }
                ],
            }

        put("root", "a", 100001, patch("add", "line 1\n"))
        put("root", "b", 110001, {"output": "hidden"}, "commandExecution")
        put(
            "root",
            "c",
            120001,
            {
                "content": [
                    {
                        "type": "text",
                        "text": "<environment_context>hidden</environment_context>",
                    },
                    {"type": "image", "url": "hidden"},
                    {"type": "text", "text": "修复队列\nhidden"},
                ]
            },
            "userMessage",
        )
        put("worker", "w", 127999, patch("delete", "line 2\n"))
        put(
            "root",
            "c",
            124001,
            patch("update", "@@ -1 +1 @@\n-old\n+new\n", "/repo/b.go"),
        )
        put("other", "x", 126001, patch("add", "other thread"))
        put("failed", "y", 300001, patch("add", "hidden", status="failed"))
        db.commit()


def test_list_groups_workers_and_orders_by_last_successful_patch(client, codex):
    res = client.get(API)
    assert res.status_code == 200
    assert res.json() == {
        "threads": [
            {"id": "root", "title": "示例", "cwd": "/repo", "updated_at": 127},
            {"id": "other", "title": "另一会话", "cwd": "/home", "updated_at": 126},
        ]
    }
    assert res.headers["Cache-Control"] == "no-store"


def test_preserves_turn_numbers_and_ordered_edits(client, codex):
    res = client.get(API + "/root")
    assert res.status_code == 200
    assert "hidden" not in res.text and "other thread" not in res.text
    latest, first = res.json()["turns"]
    assert latest == {
        "id": "c",
        "no": 3,
        "time": 120,
        "title": "修复队列",
        "status": "inProgress",
        "changes": [
            {
                "path": "src/a.go",
                "kind": "update",
                "move_path": "b.go",
                "source": "",
                "diff": "@@ -1 +1 @@\n-old\n+new\n",
            },
            {
                "path": "src/a.go",
                "kind": "delete",
                "move_path": "",
                "source": "Lily",
                "diff": "line 2\n",
            },
        ],
    }
    assert (first["no"], first["changes"][0]["diff"]) == (1, "line 1\n")
    assert client.get(API + "/failed").json()["turns"] == []
    assert client.get(API + "/x' OR 1=1 --").status_code == 404
    assert client.get(API, headers={"Host": "example.com"}).status_code == 403


def test_missing_history_is_not_created(client, tmp_path):
    for path in [API, API + "/root"]:
        res = client.get(path)
        assert res.status_code == 503 and res.json()["detail"]
    assert not list(tmp_path.glob("*.sqlite"))


def test_diff_page_uses_local_shell_without_interpolation(tmp_path, monkeypatch):
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "diff.html").write_text("demo")
    (ui / "reader.html").write_text("")
    monkeypatch.setattr(reader, "UI", ui)
    with TestClient(
        reader.create_app(tmp_path, tmp_path / "db", []),
        base_url="http://localhost:8766",
    ) as local:
        for path in ["/diff", "/diff/unknown"]:
            res = local.get(path)
            assert res.status_code == 200 and res.text == "demo"
            assert "default-src 'self'" in res.headers["Content-Security-Policy"]


def test_no_diff_routes_even_after_lan_login(tmp_path):
    host = "10.1.2.3:8766"
    base = f"https://{host}"
    lan = LanAccess(host, lambda password: password == "test")
    app = reader.create_app(tmp_path, tmp_path / "db", [], lan=lan)
    with TestClient(app, base_url=base, client=("192.168.1.4", 2024)) as remote:
        headers = {"Origin": base, "X-Outtray": "reader"}
        assert remote.post("/login", headers=headers, content="test").status_code == 204
        for path in ["/diff", "/diff/root", "/diff/root?turn=c", API, API + "/root"]:
            assert remote.get(path).status_code == 404
