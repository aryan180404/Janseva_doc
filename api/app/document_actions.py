"""Adding, reading, downloading and deleting documents."""
from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import HTTPException

from . import merge, ocr, services
from .images import ImageError, pdf_first_page_jpeg, to_jpeg
from .messages import t
from .samples import SAMPLES
from .uploads import CheckedFile, UploadError, check_upload
from .vision import DocumentReader, VisionError
from .workspace import DOCUMENT_ID, Application, Workspace, new_document_id, now, stamp

DOCUMENT_CONFIDENCE = {"text": 0.9, "vision": 0.8}


@dataclass
class _Reading:
    status: str
    note_key: str | None = None
    values: dict[str, str] = field(default_factory=dict)
    confidence: float = DOCUMENT_CONFIDENCE["text"]


def _require_type(application: Application, document_type: str) -> None:
    if document_type not in services.document_types(application.service):
        raise HTTPException(400, "This service does not use that document type")


def _existing(application: Application, document_type: str, sha256: str) -> dict | None:
    """Identical bytes with the same type are the same document."""
    hashes = application.state["document_hashes"]
    for document in application.documents:
        if document["document_type"] == document_type and hashes.get(document["id"]) == sha256:
            return document
    return None


def _short(storage_name: str) -> str:
    stem, dot, extension = storage_name.rpartition(".")
    return f"{stem[:60]}{dot}{extension}"


def _store(
    workspace: Workspace, application: Application, document_type: str, checked: CheckedFile, channel: str,
    reader: DocumentReader | None,
) -> dict:
    document_id = new_document_id()
    # "received" means it still can be (or needs no) reading; otherwise a person must look at it.
    readable = document_type == "photograph" or checked.mime_type == "text/plain" or reader is not None
    meta = {
        "id": document_id,
        "application_id": application.id,
        "document_type": document_type,
        "filename": checked.filename,
        "storage_path": f"{application.id}/{document_id}_{_short(checked.storage_name)}",
        "mime_type": checked.mime_type,
        "size_bytes": len(checked.content),
        "channel": channel,
        "status": "received" if readable else "needs_review",
        "note": None if readable else t("note_not_read", application.language),
        "uploaded_at": now(),
    }
    workspace.store.add_document(meta, checked.content)
    application.documents.append(meta)
    application.state["document_hashes"][document_id] = checked.sha256
    return meta


def _read(
    workspace: Workspace, reader: DocumentReader | None, application: Application, document: dict
) -> _Reading:
    """Reads a stored document without changing anything. May call Groq."""
    document_type = document["document_type"]
    if not ocr.ALLOWED_FIELDS.get(document_type):
        return _Reading("received")
    specs = services.field_specs(application.service)
    if document["mime_type"] == "text/plain":
        try:
            text = workspace.store.read_file(document["storage_path"]).decode("utf-8-sig")
        except UnicodeDecodeError:
            return _Reading("failed", "note_failed")
        values = ocr.read_fields(text, document_type, specs)
        confidence = DOCUMENT_CONFIDENCE["text"]
    else:
        if reader is None:
            return _Reading("needs_review", "note_not_read")
        content = workspace.store.read_file(document["storage_path"])
        try:
            is_pdf = document["mime_type"] == "application/pdf"
            image = pdf_first_page_jpeg(content) if is_pdf else to_jpeg(content)
            values = ocr.accept_document_values(reader.read_residence(image), document_type, specs)
        except (ImageError, VisionError):
            return _Reading("needs_review", "note_read_failed")
        confidence = DOCUMENT_CONFIDENCE["vision"]
    if not values:
        return _Reading("needs_review", "note_nothing_found")
    return _Reading("processed", None, values, confidence)


def _apply(workspace: Workspace, application: Application, document: dict, reading: _Reading):
    """Merge what was read into the form. Returns (field ids, history, anything changed)."""
    at = now()
    history: list[dict] = []
    extracted: list[str] = []
    for spec in application.service["fields"]:
        if spec["id"] not in reading.values:
            continue
        rows = merge.observe(
            application.fields[spec["id"]], reading.values[spec["id"]], "document", at, spec["type"],
            document_id=document["id"], confidence=reading.confidence,
        )
        extracted.append(spec["id"])
        history += stamp(rows, spec["id"], at)

    note = t(reading.note_key, application.language) if reading.note_key else None
    changed = bool(history)
    if (reading.status, note) != (document["status"], document["note"]):
        update = {"status": reading.status, "note": note}
        workspace.store.update_document(application.id, document["id"], update)
        document.update(update)
        changed = True
    return extracted, history, changed


def upload(
    workspace: Workspace, reader: DocumentReader | None, application_id: str, document_type: str,
    filename: str, content: bytes, channel: str = "web",
) -> dict:
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        _require_type(application, document_type)
        try:
            checked = check_upload(filename, content, document_type)
        except UploadError as error:
            raise HTTPException(error.status_code, str(error)) from None
        document = _existing(application, document_type, checked.sha256)
        if document is None:
            with workspace.change(application, []):
                document = _store(workspace, application, document_type, checked, channel, reader)
    return {"application": application.public(), "document_id": document["id"]}


def add_sample(workspace: Workspace, reader: DocumentReader | None, application_id: str, sample_id: str) -> dict:
    sample = SAMPLES.get(sample_id)
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        if sample is None:
            raise HTTPException(404, "Sample not found")
        document_type = sample["document_type"]
        _require_type(application, document_type)
        checked = check_upload(sample["filename"], sample["content"], document_type)
        history: list[dict] = []
        with workspace.change(application, history) as outcome:
            document = _existing(application, document_type, checked.sha256)
            added = document is None
            if added:
                document = _store(workspace, application, document_type, checked, "sample", reader)
            # Samples are text (or the photograph), so this never calls Groq.
            reading = _read(workspace, None, application, document)
            extracted, rows, changed = _apply(workspace, application, document, reading)
            history += rows
            outcome["changed"] = added or changed
    return {"application": application.public(), "document_id": document["id"], "extracted": extracted}


def extract(workspace: Workspace, reader: DocumentReader | None, application_id: str, document_id: str) -> dict:
    application = workspace.load(application_id)
    reading = _read(workspace, reader, application, application.document(document_id))  # outside the lock
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        document = application.document(document_id)  # it may have been deleted meanwhile
        history: list[dict] = []
        with workspace.change(application, history) as outcome:
            extracted, rows, outcome["changed"] = _apply(workspace, application, document, reading)
            history += rows
    return {"application": application.public(), "document_id": document_id, "extracted": extracted}


def delete(workspace: Workspace, application_id: str, document_id: str) -> dict:
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        document = application.document(document_id)
        at = now()
        history: list[dict] = []
        with workspace.change(application, history):
            for spec in application.service["fields"]:
                rows = merge.remove_document(application.fields[spec["id"]], document_id, at, spec["type"])
                history += stamp(rows, spec["id"], at)
            application.documents.remove(document)
            application.state["document_hashes"].pop(document_id, None)
        # Fields are saved first, so a failed file removal can simply be retried.
        workspace.store.delete_document(document)
    return application.public()


def file_of(workspace: Workspace, application_id: str, document_id: str) -> tuple[dict, bytes]:
    if not DOCUMENT_ID.fullmatch(document_id):
        raise HTTPException(404, "Document not found")
    document = workspace.load(application_id).document(document_id)
    return document, workspace.store.read_file(document["storage_path"])


def photograph_of(workspace: Workspace, application: Application) -> bytes | None:
    """The most recently added photograph, for the application copy."""
    photographs = [d for d in application.documents if d["document_type"] == "photograph"]
    return workspace.store.read_file(photographs[-1]["storage_path"]) if photographs else None
