"""Loading, saving and presenting one application. Every change goes through ``save``."""
from __future__ import annotations

import re
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import HTTPException

from . import english, services, stages
from .merge import new_field
from .stores import Store
from .stores.cached import CachedStore
from .validation import validate_application

APPLICATION_ID = re.compile(r"JS-[0-9a-f]{16}")
DOCUMENT_ID = re.compile(r"DOC-[0-9a-f]{16}")
PUBLIC_FIELD_KEYS = (
    "value", "status", "source", "confidence", "previous_value", "proposed", "evidence", "updated_at",
)
PUBLIC_DOCUMENT_KEYS = (
    "id", "document_type", "filename", "status", "note", "uploaded_at", "mime_type", "size_bytes", "channel",
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_application_id() -> str:
    return "JS-" + secrets.token_hex(8)


def new_document_id() -> str:
    return "DOC-" + secrets.token_hex(8)


@dataclass
class Application:
    record: dict
    documents: list[dict]
    service: dict

    @property
    def id(self) -> str:
        return self.record["id"]

    @property
    def language(self) -> str:
        return self.record["language"]

    @property
    def state(self) -> dict:
        return self.record["state"]

    @property
    def fields(self) -> dict:
        return self.state["fields"]

    def document(self, document_id: str) -> dict:
        for document in self.documents:
            if document["id"] == document_id:
                return document
        raise HTTPException(404, "Document not found")

    def field(self, field_id: str) -> tuple[dict, dict]:
        spec = services.field_specs(self.service).get(field_id)
        if spec is None:
            raise HTTPException(404, "Unknown field for this service")
        return self.fields[field_id], spec

    def validation(self) -> dict:
        return validate_application(self.fields, self.documents, self.service, self.language)

    def stage(self) -> str:
        return stages.stage_of(self.record["status"], self.validation())

    def pending_field(self) -> str | None:
        validation = self.validation()
        return stages.pending_field(
            stages.stage_of(self.record["status"], validation), validation, self.service
        )

    def say(self, role: str, text: str) -> None:
        self.state["conversation"].append({"role": role, "text": text, "at": now()})

    def ask(self, text: str) -> None:
        """Append an assistant prompt and remember exactly what was asked."""
        self.say("assistant", text)
        self.state["asked"] = stages.signature(self)

    def public(self) -> dict:
        record = self.record
        return {
            "id": record["id"],
            "service_id": record["service_id"],
            "language": record["language"],
            "status": record["status"],
            "stage": self.stage(),
            "fields": {
                spec["id"]: {
                    **{key: self.fields[spec["id"]][key] for key in PUBLIC_FIELD_KEYS},
                    "english": english.known(self.state, spec["id"], self.fields[spec["id"]]["value"]),
                }
                for spec in self.service["fields"]
            },
            "documents": [{key: d.get(key) for key in PUBLIC_DOCUMENT_KEYS} for d in self.documents],
            "conversation": self.state["conversation"],
            "pending_field_id": self.state["pending_field_id"],
            "validation": self.validation(),
            "pdf_ready": self.state["pdf_ready"],
            "consent": self.state["consent"],
            "created_at": record["created_at"],
            "updated_at": record["updated_at"],
        }


class Workspace:
    def __init__(self, store_factory, cache: bool = True):
        self._store_factory = store_factory
        self._cache = cache  # off when several processes write: another one's changes would be missed
        self._store: Store | None = None
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}
        self._pool = ThreadPoolExecutor(max_workers=16)

    @property
    def store(self) -> Store:
        with self._guard:
            if self._store is None:
                store = self._store_factory()
                self._store = CachedStore(store) if self._cache and store.name == "supabase" else store
            return self._store

    @contextmanager
    def locked(self, application_id: str):
        """Serialise read-modify-write per application (single backend process)."""
        with self._guard:
            lock = self._locks.setdefault(application_id, threading.Lock())
        with lock:
            yield

    def load(self, application_id: str) -> Application:
        if not APPLICATION_ID.fullmatch(application_id):
            raise HTTPException(404, "Application not found")
        if self.store.name == "supabase":
            # Two network trips: make them at the same time.
            listing = self._pool.submit(self.store.list_documents, application_id)
            record = self.store.get_application(application_id)
            documents = listing.result() if record is not None else []
        else:
            record = self.store.get_application(application_id)
            documents = self.store.list_documents(application_id) if record is not None else []
        if record is None:
            raise HTTPException(404, "Application not found")
        service = services.get_service(record["service_id"])
        if service is None:
            raise HTTPException(409, "This application uses a service that no longer exists")
        for spec in service["fields"]:
            record["state"]["fields"].setdefault(spec["id"], new_field())
        return Application(record, documents, service)

    def create(self, service: dict, language: str) -> Application:
        at = now()
        record = {
            "id": new_application_id(),
            "service_id": service["id"],
            "language": language,
            "status": "collecting",
            "state": {
                "fields": {spec["id"]: new_field() for spec in service["fields"]},
                "conversation": [],
                "asked": None,
                "pending_field_id": None,
                "pdf_ready": False,
                "consent": {"version": "v0-draft", "language": language, "at": at},
                "clarifications": [],
                "document_hashes": {},
            },
            "created_at": at,
            "updated_at": at,
        }
        application = Application(record, [], service)
        record["state"]["pending_field_id"] = application.pending_field()
        application.ask(stages.prompt(application))
        self.store.create_application(record)
        return application

    def refresh(self, application: Application, changed: bool) -> None:
        """Recompute status and the pending field after a mutation.

        ``changed`` means fields or documents changed, which voids an earlier confirmation.
        """
        record, state = application.record, application.state
        if changed:
            state["pdf_ready"] = False
            if record["status"] == "confirmed":
                record["status"] = "collecting"
        if record["status"] != "confirmed":
            record["status"] = "ready_for_review" if application.validation()["ready"] else "collecting"
        state["pending_field_id"] = application.pending_field()
        record["updated_at"] = now()

    def persist(self, application: Application, history: list[dict], had_pdf: bool) -> None:
        if history and self.store.name == "supabase":
            # Two network trips: make them at the same time.
            written = self._pool.submit(self.store.add_history, application.id, history)
            self.store.update_application(application.record)
            written.result()
        else:
            self.store.update_application(application.record)
            self.store.add_history(application.id, history)
        if had_pdf and not application.state["pdf_ready"]:
            self.store.delete_pdf(application.id)  # the old copy no longer matches the data

    @contextmanager
    def change(self, application: Application, history: list[dict], changed: bool = True):
        """For changes made outside the conversation (upload, extract, delete, edit, resolve).

        Take the snapshot before mutating, mutate inside the block, appending history rows to
        ``history``. If what should be asked next has changed, the new prompt is added.
        """
        before = stages.signature(application)
        had_pdf = application.state["pdf_ready"]
        outcome = {"changed": changed}
        yield outcome
        self.refresh(application, outcome["changed"])
        if stages.signature(application) != before:
            application.ask(stages.prompt(application))
        self.persist(application, history, had_pdf)


def stamp(rows: list[dict], field_id: str, at: str) -> list[dict]:
    return [{"field_id": field_id, **row, "at": at} for row in rows]
