"""Changes made on screen: manual edits, conflict resolution, confirmation."""
from __future__ import annotations

from fastapi import HTTPException

from . import aadhaar, merge, stages
from .values import clean_text, validate_value
from .workspace import Workspace, now, stamp

MAX_VALUE = 1000


def _citizen_value(raw: str, spec: dict) -> str:
    """A value typed by the citizen: Aadhaar removed, canonical when valid, "" to clear."""
    if len(raw) > MAX_VALUE:
        raise HTTPException(400, f"{spec['id']} is too long")
    value = aadhaar.redact(clean_text(raw, multiline=spec["type"] == "textarea"))
    if not value:
        return ""
    # Invalid input is kept as typed so validation.errors can point at it.
    return validate_value(spec["type"], value, spec["id"])[0]


def patch_fields(workspace: Workspace, application_id: str, values: dict[str, str]) -> dict:
    if not values:
        raise HTTPException(400, "fields is required")
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        specs = {spec["id"]: spec for spec in application.service["fields"]}
        unknown = [field_id for field_id in values if field_id not in specs]
        if unknown:
            raise HTTPException(400, "Unknown field for this service: " + ", ".join(sorted(unknown))[:200])
        cleaned = {field_id: _citizen_value(raw, specs[field_id]) for field_id, raw in values.items()}
        at = now()
        history: list[dict] = []
        with workspace.change(application, history) as outcome:
            for field_id, value in cleaned.items():
                rows = merge.manual_edit(application.fields[field_id], value, at, specs[field_id]["type"])
                history += stamp(rows, field_id, at)
            outcome["changed"] = bool(history)
    return application.public()


def resolve_conflict(
    workspace: Workspace, application_id: str, field_id: str, choice: str, value: str | None, note: str | None
) -> dict:
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        field, spec = application.field(field_id)
        if field["status"] != "needs_confirmation":
            raise HTTPException(409, "This field has no open conflict to resolve")
        custom = None
        if choice == "custom":
            custom = _citizen_value(value or "", spec)
            if not custom:
                raise HTTPException(400, "A value is required when choice is custom")
            if validate_value(spec["type"], custom, field_id)[1]:
                raise HTTPException(400, f"That is not a valid value for {field_id}")
        at = now()
        history: list[dict] = []
        with workspace.change(application, history):
            history += stamp(merge.resolve(field, choice, at, spec["type"], custom), field_id, at)
            clarification = aadhaar.redact(clean_text(note or ""))[:500]
            if clarification:
                application.state["clarifications"].append(
                    {"field_id": field_id, "choice": choice, "note": clarification, "at": at}
                )
    return application.public()


def confirm_field(workspace: Workspace, application_id: str, field_id: str) -> dict:
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        field, spec = application.field(field_id)
        if field["value"] is not None and validate_value(spec["type"], field["value"], field_id)[1]:
            raise HTTPException(409, "This value is not valid; correct it first")
        at = now()
        history: list[dict] = []
        with workspace.change(application, history) as outcome:
            try:
                history += stamp(merge.confirm(field, at), field_id, at)
            except merge.MergeError as error:
                raise HTTPException(409, str(error)) from None
            outcome["changed"] = bool(history)
    return application.public()


def confirm_application(workspace: Workspace, application_id: str) -> dict:
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        validation = application.validation()
        if not validation["ready"]:
            raise HTTPException(409, "The application is not ready: fields, documents or conflicts are outstanding")
        if application.record["status"] != "confirmed":
            before = stages.signature(application)
            application.record["status"] = "confirmed"
            workspace.refresh(application, changed=False)
            if stages.signature(application) != before:
                application.ask(stages.prompt(application))
            workspace.persist(application, [], application.state["pdf_ready"])
    return application.public()
