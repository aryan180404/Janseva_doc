"""Store interface.

Application record: id, service_id, language, status, state (dict), created_at, updated_at.
Document meta: id, application_id, document_type, filename, storage_path, mime_type,
size_bytes, channel, status, note, uploaded_at.
"""
from __future__ import annotations

from typing import Protocol

BUCKET = "citizen-documents"
DOCUMENT_COLUMNS = (
    "id", "application_id", "document_type", "filename", "storage_path", "mime_type",
    "size_bytes", "channel", "status", "note", "uploaded_at",
)
HISTORY_COLUMNS = ("field_id", "old_value", "new_value", "source", "action", "at")


def pdf_path(application_id: str) -> str:
    return f"{application_id}/generated/application.pdf"


class StoreError(Exception):
    """Storage failed. The message is safe to show: no secrets or citizen data."""


class Store(Protocol):
    name: str

    def create_application(self, record: dict) -> None: ...
    def get_application(self, application_id: str) -> dict | None: ...
    def update_application(self, record: dict) -> None: ...
    def list_applications(self) -> list[dict]:
        """Newest first; each record also has ``document_count``."""

    def find_by_mobile(self, mobile: str) -> list[dict]:
        """Applications whose mobile field is exactly these 10 digits."""

    def add_history(self, application_id: str, rows: list[dict]) -> None: ...
    def get_history(self, application_id: str) -> list[dict]: ...

    def add_document(self, meta: dict, content: bytes) -> None: ...
    def list_documents(self, application_id: str) -> list[dict]: ...
    def update_document(self, application_id: str, document_id: str, changes: dict) -> None: ...
    def delete_document(self, meta: dict) -> None:
        """Remove the file and the metadata row."""

    def read_file(self, storage_path: str) -> bytes: ...
    def save_pdf(self, application_id: str, content: bytes) -> None: ...
    def read_pdf(self, application_id: str) -> bytes | None: ...
    def delete_pdf(self, application_id: str) -> None: ...
