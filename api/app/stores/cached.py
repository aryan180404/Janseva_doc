"""Write-through memory cache in front of a remote store.

One turn reads the same application four times; each read is a network trip. Only one backend process
writes, so what this process last wrote is current. Anything that changes documents drops the entry.
"""
from __future__ import annotations

import copy
import threading

_DROPS = ("add_document", "update_document", "delete_document")


class CachedStore:
    def __init__(self, inner):
        self._inner = inner
        self._lock = threading.Lock()
        self._records: dict[str, dict] = {}
        self._documents: dict[str, list[dict]] = {}
        self._writes = 0  # a read that began before a write may be out of date, so it is not kept

    def __getattr__(self, name):
        method = getattr(self._inner, name)
        if name not in _DROPS:
            return method

        def call(*args, **kwargs):
            try:
                return method(*args, **kwargs)
            finally:
                with self._lock:
                    self._writes += 1
                    self._documents.clear()

        return call

    def get_application(self, application_id: str):
        with self._lock:
            if application_id in self._records:
                return copy.deepcopy(self._records[application_id])
            writes = self._writes
        record = self._inner.get_application(application_id)
        if record is not None:
            self._remember(record, writes)
        return record

    def create_application(self, record: dict) -> None:
        self._inner.create_application(record)
        self._remember(record)
        with self._lock:
            self._documents[record["id"]] = []

    def update_application(self, record: dict) -> None:
        try:
            self._inner.update_application(record)
        except Exception:
            with self._lock:
                self._writes += 1
                self._records.pop(record["id"], None)
            raise
        self._remember(record)

    def list_documents(self, application_id: str) -> list[dict]:
        with self._lock:
            if application_id in self._documents:
                return copy.deepcopy(self._documents[application_id])
            writes = self._writes
        documents = self._inner.list_documents(application_id)
        with self._lock:
            if self._writes == writes:
                self._documents[application_id] = copy.deepcopy(documents)
        return documents

    def _remember(self, record: dict, read_at: int | None = None) -> None:
        """``read_at`` is the write count when a read began; None for a write."""
        with self._lock:
            if read_at is None:
                self._writes += 1
            elif read_at != self._writes:
                return
            if len(self._records) > 200:
                self._records.clear()
                self._documents.clear()
            self._records[record["id"]] = copy.deepcopy(record)