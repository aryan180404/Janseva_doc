"""SQLite plus files under the data directory (api/data by default)."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .base import DOCUMENT_COLUMNS, HISTORY_COLUMNS, StoreError, pdf_path

_SCHEMA = """
create table if not exists applications (
  id text primary key, service_id text not null, language text not null, status text not null,
  state text not null, created_at text not null, updated_at text not null
);
create table if not exists documents (
  id text primary key, application_id text not null references applications(id) on delete cascade,
  document_type text not null, filename text not null, storage_path text not null, mime_type text not null,
  size_bytes integer not null, channel text not null, status text not null, note text, uploaded_at text not null
);
create table if not exists field_history (
  id integer primary key autoincrement,
  application_id text not null references applications(id) on delete cascade,
  field_id text not null, old_value text, new_value text, source text, action text not null, at text not null
);
"""


class LocalStore:
    name = "local"

    def __init__(self, data_dir: Path):
        self.root = Path(data_dir).resolve()
        self.files = self.root / "files"
        os.makedirs(self._os_path(self.files), exist_ok=True)
        self.database = self.root / "janseva.db"
        with self._connect() as connection, connection:
            connection.executescript(_SCHEMA)

    def _connect(self):
        connection = sqlite3.connect(self.database, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("pragma foreign_keys = on")
        return closing(connection)

    def _run(self, sql: str, parameters=()) -> list[dict]:
        with self._connect() as connection, connection:
            return [dict(row) for row in connection.execute(sql, parameters).fetchall()]

    @staticmethod
    def _os_path(path: Path) -> str:
        # Deep project folders plus two ids can pass Windows' 260-character limit.
        text = str(path)
        if os.name == "nt" and not text.startswith("\\\\"):
            return "\\\\?\\" + text
        return text

    def _file(self, storage_path: str) -> Path:
        path = (self.files / storage_path).resolve()
        if not path.is_relative_to(self.files):
            raise StoreError("Invalid storage path")
        return path

    def _write(self, storage_path: str, content: bytes) -> None:
        path = self._file(storage_path)
        os.makedirs(self._os_path(path.parent), exist_ok=True)
        with open(self._os_path(path), "wb") as handle:
            handle.write(content)

    def _remove(self, storage_path: str) -> None:
        try:
            os.remove(self._os_path(self._file(storage_path)))
        except FileNotFoundError:
            pass
        except OSError:
            raise StoreError("Could not delete the stored file") from None

    # applications

    def create_application(self, record: dict) -> None:
        self._run(
            "insert into applications (id, service_id, language, status, state, created_at, updated_at) "
            "values (:id, :service_id, :language, :status, :state, :created_at, :updated_at)",
            {**record, "state": json.dumps(record["state"], ensure_ascii=False)},
        )

    @staticmethod
    def _record(row: dict) -> dict:
        return {**row, "state": json.loads(row["state"])}

    def get_application(self, application_id: str) -> dict | None:
        rows = self._run("select * from applications where id = ?", (application_id,))
        return self._record(rows[0]) if rows else None

    def update_application(self, record: dict) -> None:
        self._run(
            "update applications set language = :language, status = :status, state = :state, "
            "updated_at = :updated_at where id = :id",
            {
                "id": record["id"], "language": record["language"], "status": record["status"],
                "state": json.dumps(record["state"], ensure_ascii=False), "updated_at": record["updated_at"],
            },
        )

    def list_applications(self) -> list[dict]:
        rows = self._run(
            "select a.*, (select count(*) from documents d where d.application_id = a.id) as document_count "
            "from applications a order by a.created_at desc, a.rowid desc"
        )
        return [self._record(row) for row in rows]

    def find_by_mobile(self, mobile: str) -> list[dict]:
        rows = self._run(
            "select * from applications where json_extract(state, '$.fields.mobile.value') = ? "
            "order by created_at desc",
            (mobile,),
        )
        return [self._record(row) for row in rows]

    # history

    def add_history(self, application_id: str, rows: list[dict]) -> None:
        if not rows:
            return
        with self._connect() as connection, connection:
            connection.executemany(
                "insert into field_history (application_id, field_id, old_value, new_value, source, action, at) "
                "values (:application_id, :field_id, :old_value, :new_value, :source, :action, :at)",
                [{**row, "application_id": application_id} for row in rows],
            )

    def get_history(self, application_id: str) -> list[dict]:
        return self._run(
            f"select {', '.join(HISTORY_COLUMNS)} from field_history where application_id = ? order by id",
            (application_id,),
        )

    # documents

    def add_document(self, meta: dict, content: bytes) -> None:
        self._write(meta["storage_path"], content)
        try:
            self._run(
                f"insert into documents ({', '.join(DOCUMENT_COLUMNS)}) "
                f"values ({', '.join(':' + c for c in DOCUMENT_COLUMNS)})",
                meta,
            )
        except sqlite3.Error:
            self._remove(meta["storage_path"])
            raise StoreError("Could not record the document") from None

    def list_documents(self, application_id: str) -> list[dict]:
        return self._run(
            "select * from documents where application_id = ? order by uploaded_at, rowid", (application_id,)
        )

    def update_document(self, application_id: str, document_id: str, changes: dict) -> None:
        columns = [c for c in changes if c in DOCUMENT_COLUMNS]
        self._run(
            f"update documents set {', '.join(f'{c} = ?' for c in columns)} where id = ? and application_id = ?",
            (*[changes[c] for c in columns], document_id, application_id),
        )

    def delete_document(self, meta: dict) -> None:
        self._remove(meta["storage_path"])
        self._run(
            "delete from documents where id = ? and application_id = ?", (meta["id"], meta["application_id"])
        )

    # files

    def read_file(self, storage_path: str) -> bytes:
        try:
            with open(self._os_path(self._file(storage_path)), "rb") as handle:
                return handle.read()
        except OSError:
            raise StoreError("The stored file could not be read") from None

    def save_pdf(self, application_id: str, content: bytes) -> None:
        self._write(pdf_path(application_id), content)

    def read_pdf(self, application_id: str) -> bytes | None:
        if not os.path.exists(self._os_path(self._file(pdf_path(application_id)))):
            return None
        return self.read_file(pdf_path(application_id))

    def delete_pdf(self, application_id: str) -> None:
        self._remove(pdf_path(application_id))
