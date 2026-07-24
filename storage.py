"""
Simple SQLite-backed storage for tasks / schedule items.

Each task belongs to a Telegram chat_id, so the same bot/database can
safely serve more than one person without mixing up their lists.
"""
import sqlite3
import datetime as dt
from contextlib import contextmanager

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    notes TEXT,
    due_at TEXT,              -- ISO 8601 datetime, in UTC, or NULL if no specific time
    priority TEXT DEFAULT 'normal',   -- low | normal | high
    status TEXT DEFAULT 'pending',    -- pending | done
    notified INTEGER DEFAULT 0,       -- 1 once a reminder has been sent
    created_at TEXT NOT NULL
);
"""


@contextmanager
def _conn():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with _conn() as conn:
        conn.execute(SCHEMA)


def add_task(chat_id: int, title: str, due_at: str | None = None,
             notes: str | None = None, priority: str = "normal") -> int:
    """due_at, if given, must be an ISO 8601 UTC datetime string."""
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO tasks (chat_id, title, notes, due_at, priority, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (chat_id, title, notes, due_at, priority,
             dt.datetime.utcnow().isoformat()),
        )
        return cur.lastrowid


def list_tasks(chat_id: int, status: str | None = "pending"):
    with _conn() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE chat_id = ? AND status = ? ORDER BY "
                "(due_at IS NULL), due_at ASC",
                (chat_id, status),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE chat_id = ? ORDER BY (due_at IS NULL), due_at ASC",
                (chat_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def get_task(task_id: int):
    with _conn() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else None


def complete_task(chat_id: int, task_id: int) -> bool:
    with _conn() as conn:
        cur = conn.execute(
            "UPDATE tasks SET status = 'done' WHERE id = ? AND chat_id = ?",
            (task_id, chat_id),
        )
        return cur.rowcount > 0


def delete_task(chat_id: int, task_id: int) -> bool:
    with _conn() as conn:
        cur = conn.execute(
            "DELETE FROM tasks WHERE id = ? AND chat_id = ?", (task_id, chat_id)
        )
        return cur.rowcount > 0


def update_task(chat_id: int, task_id: int, **fields) -> bool:
    if not fields:
        return False
    allowed = {"title", "notes", "due_at", "priority", "status"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return False
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    with _conn() as conn:
        cur = conn.execute(
            f"UPDATE tasks SET {set_clause} WHERE id = ? AND chat_id = ?",
            (*fields.values(), task_id, chat_id),
        )
        return cur.rowcount > 0


def get_due_soon(lead_minutes: int):
    """
    Across ALL chats: tasks that are due within `lead_minutes` from now
    (or already overdue) that are still pending and haven't been notified yet.
    """
    horizon = (dt.datetime.utcnow() + dt.timedelta(minutes=lead_minutes)).isoformat()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE status = 'pending' AND notified = 0 "
            "AND due_at IS NOT NULL AND due_at <= ?",
            (horizon,),
        ).fetchall()
        return [dict(r) for r in rows]


def mark_notified(task_id: int):
    with _conn() as conn:
        conn.execute("UPDATE tasks SET notified = 1 WHERE id = ?", (task_id,))


def get_all_chat_ids():
    with _conn() as conn:
        rows = conn.execute("SELECT DISTINCT chat_id FROM tasks").fetchall()
        return [r["chat_id"] for r in rows]
