"""Supabase over its REST APIs (PostgREST and Storage). Schema: supabase/migrations.

Header rule (Supabase API keys docs): new ``sb_secret_...`` keys are not JWTs and go on the
``apikey`` header only. Legacy ``service_role`` JWT keys also go in ``Authorization: Bearer``.
Any failure raises StoreError; there is no fallback to local storage.
"""
from __future__ import annotations

from urllib.parse import quote

import httpx

from ..http import Client
from .base import BUCKET, HISTORY_COLUMNS, StoreError, pdf_path

TIMEOUT_SECONDS = 30.0


def auth_headers(key: str) -> dict[str, str]:
    if key.startswith("sb_publishable_"):
        raise StoreError("Supabase is configured with a publishable key; a secret key is required")
    if key.startswith("sb_secret_"):
        return {"apikey": key}
    return {"apikey": key, "Authorization": f"Bearer {key}"}


def connection_problem(error: Exception) -> str:
    """Why no response came, in words that point at the fix. Never includes the key."""
    if isinstance(error, (httpx.UnsupportedProtocol, httpx.InvalidURL, UnicodeError)):
        return "SUPABASE_URL is not a valid address; it should look like https://<project-ref>.supabase.co"
    if isinstance(error, httpx.TimeoutException):
        return "could not connect (timed out); the project may be paused or restoring"
    text = str(error).lower()
    if any(word in text for word in ("name or service not known", "nodename nor servname", "getaddrinfo",
                                     "name resolution", "no address associated", "-2]", "-3]", "11001")):
        return ("could not connect: the host in SUPABASE_URL was not found; check it in Supabase > Project Settings"
                " > API, and that the project exists and is not paused")
    if "certificate" in text or "ssl" in text or "tls" in text:
        return "could not connect: secure connection (TLS) failed"
    return "could not connect"


def _missing_object(response: httpx.Response) -> bool:
    """Storage reports a missing object as 404, or as 400 with statusCode "404" in the body."""
    if response.status_code == 404:
        return True
    if response.status_code != 400:
        return False
    try:
        body = response.json()
        return str(body.get("statusCode")) == "404" or body.get("error") in ("not_found", "NoSuchKey")
    except (ValueError, AttributeError):
        return False


class SupabaseStore:
    name = "supabase"

    def __init__(self, url: str, key: str, client: httpx.Client | None = None):
        self.url = url.rstrip("/")
        self._headers = auth_headers(key)
        self._client = client or Client(timeout=TIMEOUT_SECONDS)

    def _send(self, what: str, method: str, path: str, *, headers=None, allow_missing=False, **kwargs):
        try:
            response = self._client.request(
                method, self.url + path, headers={**self._headers, **(headers or {})}, **kwargs
            )
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError) as error:
            raise StoreError(f"Supabase {what} failed: {connection_problem(error)}") from None
        if response.is_success:
            return response
        if allow_missing and _missing_object(response):
            return None
        # The response body is deliberately left out: it can echo row data.
        raise StoreError(f"Supabase {what} failed (HTTP {response.status_code})")

    def _rows(self, what: str, table: str, params: dict) -> list[dict]:
        response = self._send(what, "GET", f"/rest/v1/{table}", params=params)
        try:
            rows = response.json()
        except ValueError:
            rows = None
        if not isinstance(rows, list):
            raise StoreError(f"Supabase {what} failed: unexpected response")
        return rows

    def _insert(self, what: str, table: str, body) -> None:
        self._send(what, "POST", f"/rest/v1/{table}", json=body, headers={"Prefer": "return=minimal"})

    def _update(self, what: str, table: str, params: dict, changes: dict) -> None:
        response = self._send(
            what, "PATCH", f"/rest/v1/{table}", params=params, json=changes,
            headers={"Prefer": "return=representation"},
        )
        try:
            updated = response.json()
        except ValueError:
            updated = None
        if not updated:
            raise StoreError(f"Supabase {what} failed: no row was updated")

    # applications

    def create_application(self, record: dict) -> None:
        self._insert("application insert", "applications", record)

    def get_application(self, application_id: str) -> dict | None:
        rows = self._rows("application read", "applications", {"id": f"eq.{application_id}", "select": "*"})
        return rows[0] if rows else None

    def update_application(self, record: dict) -> None:
        changes = {key: record[key] for key in ("language", "status", "state", "updated_at")}
        self._update("application update", "applications", {"id": f"eq.{record['id']}"}, changes)

    def list_applications(self) -> list[dict]:
        records = self._rows(
            "application list", "applications", {"select": "*", "order": "created_at.desc", "limit": "200"}
        )
        if not records:
            return []
        ids = ",".join(record["id"] for record in records)
        counts: dict[str, int] = {}
        for row in self._rows(
            "document count", "documents", {"select": "application_id", "application_id": f"in.({ids})"}
        ):
            counts[row["application_id"]] = counts.get(row["application_id"], 0) + 1
        return [{**record, "document_count": counts.get(record["id"], 0)} for record in records]

    def find_by_mobile(self, mobile: str) -> list[dict]:
        if not (mobile.isascii() and mobile.isdigit()):
            return []
        return self._rows(
            "application search",
            "applications",
            {"select": "*", "state->fields->mobile->>value": f"eq.{mobile}", "order": "created_at.desc"},
        )

    # history

    def add_history(self, application_id: str, rows: list[dict]) -> None:
        if rows:
            self._insert(
                "history insert", "field_history", [{**row, "application_id": application_id} for row in rows]
            )

    def get_history(self, application_id: str) -> list[dict]:
        return self._rows(
            "history read",
            "field_history",
            {"application_id": f"eq.{application_id}", "select": ",".join(HISTORY_COLUMNS), "order": "id.asc"},
        )

    # documents

    def add_document(self, meta: dict, content: bytes) -> None:
        self._upload(meta["storage_path"], content, meta["mime_type"], upsert=False)
        try:
            self._insert("document insert", "documents", meta)
        except StoreError:
            try:
                self._delete_object(meta["storage_path"])
            except StoreError:
                pass  # report the original failure
            raise

    def list_documents(self, application_id: str) -> list[dict]:
        return self._rows(
            "document list",
            "documents",
            {"application_id": f"eq.{application_id}", "select": "*", "order": "uploaded_at.asc,id.asc"},
        )

    def update_document(self, application_id: str, document_id: str, changes: dict) -> None:
        self._update(
            "document update",
            "documents",
            {"id": f"eq.{document_id}", "application_id": f"eq.{application_id}"},
            changes,
        )

    def delete_document(self, meta: dict) -> None:
        # File first: if this fails the row still points at it and the delete can be retried.
        self._delete_object(meta["storage_path"])
        self._send(
            "document delete",
            "DELETE",
            "/rest/v1/documents",
            params={"id": f"eq.{meta['id']}", "application_id": f"eq.{meta['application_id']}"},
            headers={"Prefer": "return=minimal"},
        )

    # files

    @staticmethod
    def _object(storage_path: str) -> str:
        return f"{BUCKET}/{quote(storage_path, safe='/')}"

    def _upload(self, storage_path: str, content: bytes, mime_type: str, upsert: bool) -> None:
        self._send(
            "file upload",
            "POST",
            f"/storage/v1/object/{self._object(storage_path)}",
            content=content,
            headers={"Content-Type": mime_type, "x-upsert": "true" if upsert else "false"},
        )

    def _delete_object(self, storage_path: str) -> None:
        self._send(
            "file delete", "DELETE", f"/storage/v1/object/{self._object(storage_path)}", allow_missing=True
        )

    def _download(self, storage_path: str, allow_missing: bool) -> bytes | None:
        response = self._send(
            "file download",
            "GET",
            f"/storage/v1/object/authenticated/{self._object(storage_path)}",
            allow_missing=allow_missing,
        )
        return None if response is None else response.content

    def read_file(self, storage_path: str) -> bytes:
        return self._download(storage_path, allow_missing=False)

    def save_pdf(self, application_id: str, content: bytes) -> None:
        self._upload(pdf_path(application_id), content, "application/pdf", upsert=True)

    def read_pdf(self, application_id: str) -> bytes | None:
        return self._download(pdf_path(application_id), allow_missing=True)

    def delete_pdf(self, application_id: str) -> None:
        self._delete_object(pdf_path(application_id))
