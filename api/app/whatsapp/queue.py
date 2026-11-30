"""SQLite persistence for WhatsApp: seen message ids, pending jobs and per-sender state.

Always SQLite (data/whatsapp.db), whichever store holds applications. A job's content is wiped
as soon as it has been handled; only the message id is kept, to drop redeliveries.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

MAX_ATTEMPTS = 3
_SCHEMA = """
create table if not exists jobs (
  message_id text primary key, wa_id text not null, payload text not null,
  status text not null default 'pending', attempts integer not null default 0, created_at text not null
);
create table if not exists senders (wa_id text primary key, state text not null, updated_at text not null);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WhatsAppQueue:
    def __init__(self, data_dir: Path):
        self.path = Path(data_dir).resolve() / "whatsapp.db"
        self._ready = False
        self._lock = threading.Lock()

    def _connect(self):
        with self._lock:
            if not self._ready:
                os.makedirs(self.path.parent, exist_ok=True)
                with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
                    connection.executescript(_SCHEMA)
                self._ready = True
        return closing(sqlite3.connect(self.path, timeout=10))

    def _run(self, sql: str, parameters=()) -> tuple[list[tuple], int]:
        with self._connect() as connection, connection:
            cursor = connection.execute(sql, parameters)
            return cursor.fetchall(), cursor.rowcount

    def add(self, message_id: str, wa_id: str, payload: dict) -> bool:
        """False if this message id was already received."""
        _, count = self._run(
            "insert or ignore into jobs (message_id, wa_id, payload, created_at) values (?, ?, ?, ?)",
            (message_id, wa_id, json.dumps(payload, ensure_ascii=False), _now()),
        )
        return count == 1

    def pending(self) -> list[tuple[str, dict]]:
        rows, _ = self._run("select message_id, payload from jobs where status = 'pending' order by rowid")
        return [(message_id, json.loads(payload)) for message_id, payload in rows]

    def done(self, message_id: str) -> None:
        self._run("update jobs set status = 'done', payload = '' where message_id = ?", (message_id,))

    def failed_attempt(self, message_id: str) -> bool:
        """True when the job has used up its attempts and has been given up."""
        self._run("update jobs set attempts = attempts + 1 where message_id = ?", (message_id,))
        rows, _ = self._run("select attempts from jobs where message_id = ?", (message_id,))
        if rows and rows[0][0] >= MAX_ATTEMPTS:
            self._run("update jobs set status = 'failed', payload = '' where message_id = ?", (message_id,))
            return True
        return False

    def sender(self, wa_id: str) -> dict:
        rows, _ = self._run("select state from senders where wa_id = ?", (wa_id,))
        return json.loads(rows[0][0]) if rows else {}

    def save_sender(self, wa_id: str, state: dict) -> None:
        self._run(
            "insert into senders (wa_id, state, updated_at) values (?, ?, ?) "
            "on conflict (wa_id) do update set state = excluded.state, updated_at = excluded.updated_at",
            (wa_id, json.dumps(state, ensure_ascii=False), _now()),
        )
