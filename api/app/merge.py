"""Deterministic merge rules over one field dict. Every function mutates the field in place
and returns history rows ``{old_value, new_value, source, action}``.

``status_before_conflict`` is internal bookkeeping and is never sent to clients.
"""
from __future__ import annotations

from .values import comparison_key


class MergeError(Exception):
    """The requested transition is not allowed in the field's current state."""


def new_field() -> dict:
    return {
        "value": None, "status": "missing", "source": None, "confidence": None,
        "previous_value": None, "proposed": None, "evidence": [], "updated_at": None,
    }


def _history(old, new, source, action) -> dict:
    return {"old_value": old, "new_value": new, "source": source, "action": action}


def _same(a: str, b: str, field_type: str) -> bool:
    return comparison_key(a, field_type) == comparison_key(b, field_type)


def _seen(field: dict, value: str, source: str, document_id: str | None, field_type: str) -> bool:
    return any(
        e["source"] == source and e["document_id"] == document_id and _same(e["value"], value, field_type)
        for e in field["evidence"]
    )


def _add_evidence(field, value, source, document_id, at, field_type) -> None:
    if not _seen(field, value, source, document_id, field_type):
        field["evidence"].append({"source": source, "value": value, "document_id": document_id, "at": at})


def _set_value(field, value, status, source, confidence, at) -> None:
    field.update(
        previous_value=field["value"] if field["value"] is not None else field["previous_value"],
        value=value, status=status, source=source, confidence=confidence, proposed=None, updated_at=at,
    )
    field.pop("status_before_conflict", None)


def document_backed(field: dict, field_type: str) -> bool:
    """The *current* value is supported by a document."""
    if field["source"] == "document":
        return True
    return any(
        e["source"] == "document" and field["value"] is not None and _same(e["value"], field["value"], field_type)
        for e in field["evidence"]
    )


def observe(field, value, source, at, field_type, document_id=None, confidence=None) -> list[dict]:
    """A value from voice, text or a document (rules 1-5 and 7)."""
    # Re-reading the same document must not undo what the citizen decided about it.
    if document_id and field["value"] is not None and _seen(field, value, source, document_id, field_type):
        return []
    _add_evidence(field, value, source, document_id, at, field_type)

    if field["value"] is None or field["status"] in ("missing", "rejected"):
        old = field["value"]
        status = "ocr_extracted" if source == "document" else "user_reported"
        _set_value(field, value, status, source, confidence, at)
        return [_history(old, value, source, "set")]

    if _same(value, field["value"], field_type):
        return []  # matching evidence never changes status

    proposed = {"value": value, "source": source, "document_id": document_id, "confidence": confidence}
    if field["status"] == "needs_confirmation":
        previous = field["proposed"]
        field.update(proposed=proposed, updated_at=at)
        if previous and _same(previous["value"], value, field_type):
            return []
        return [_history(field["value"], value, source, "proposed_updated")]

    if source != "document" and field["status"] == "user_reported" and not document_backed(field, field_type):
        old = field["value"]
        _set_value(field, value, "user_reported", source, confidence, at)
        return [_history(old, value, source, "correction")]

    field["status_before_conflict"] = field["status"]
    field.update(status="needs_confirmation", proposed=proposed, updated_at=at)
    return [_history(field["value"], value, source, "conflict")]


def manual_edit(field, value: str, at, field_type) -> list[dict]:
    """An explicit citizen edit overwrites (rule 6). An empty string clears the field."""
    old = field["value"]
    if value == "":
        if old is None and field["status"] == "missing":
            return []
        field.update(
            previous_value=old, value=None, status="missing", source=None, confidence=None,
            proposed=None, updated_at=at,
        )
        field.pop("status_before_conflict", None)
        return [_history(old, None, "manual", "cleared")]
    if old == value and field["status"] != "needs_confirmation":
        return []  # re-saving an unchanged form is not an edit
    _add_evidence(field, value, "manual", None, at, field_type)
    _set_value(field, value, "user_reported", "manual", 1.0, at)
    return [_history(old, value, "manual", "manual_edit")]


def resolve(field, choice: str, at, field_type, custom_value: str | None = None, source: str = "manual") -> list[dict]:
    """``source`` is how the citizen answered: on screen ("manual"), by voice or by text."""
    if field["status"] != "needs_confirmation" or not field["proposed"]:
        raise MergeError("This field has no open conflict to resolve")
    old = field["value"]
    if choice == "current":
        field.update(status="confirmed", proposed=None, updated_at=at)
        field.pop("status_before_conflict", None)
        return [_history(old, old, source, "resolve_current")]
    if choice == "proposed":
        proposed = field["proposed"]
        _set_value(field, proposed["value"], "confirmed", proposed["source"], proposed["confidence"], at)
        return [_history(old, proposed["value"], proposed["source"], "resolve_proposed")]
    if choice == "custom" and custom_value:
        _add_evidence(field, custom_value, source, None, at, field_type)
        _set_value(field, custom_value, "confirmed", source, 1.0, at)
        return [_history(old, custom_value, source, "resolve_custom")]
    raise ValueError("A custom resolution needs a value")


def confirm(field, at) -> list[dict]:
    if field["status"] in ("needs_confirmation", "missing", "rejected") or field["value"] is None:
        raise MergeError(
            "Resolve the conflict first" if field["status"] == "needs_confirmation"
            else "There is no value to confirm"
        )
    if field["status"] == "confirmed":
        return []
    field.update(status="confirmed", updated_at=at)
    return [_history(field["value"], field["value"], field["source"], "confirm")]


def remove_document(field, document_id: str, at, field_type) -> list[dict]:
    """Amendment 5: forget a deleted document without touching citizen-confirmed values."""
    had_evidence = any(e["document_id"] == document_id for e in field["evidence"])
    proposed_from_it = bool(field["proposed"]) and field["proposed"]["document_id"] == document_id
    if not had_evidence and not proposed_from_it:
        return []

    value_was_from_it = field["value"] is not None and any(
        e["document_id"] == document_id and _same(e["value"], field["value"], field_type)
        for e in field["evidence"]
    )
    field["evidence"] = [e for e in field["evidence"] if e["document_id"] != document_id]
    field["updated_at"] = at
    history = []

    if proposed_from_it:
        history.append(_history(field["value"], field["value"], "document", "proposal_removed"))
        field.update(proposed=None, status=field.pop("status_before_conflict", "user_reported"))

    in_conflict = field["status"] == "needs_confirmation"
    base_status = field.get("status_before_conflict") if in_conflict else field["status"]
    if not value_was_from_it or base_status != "ocr_extracted":
        return history

    support = [e for e in field["evidence"] if _same(e["value"], field["value"], field_type)]
    documents = [e for e in support if e["source"] == "document"]
    if documents:
        return history  # another document says the same thing
    if support:  # the citizen said it too
        source = support[-1]["source"]
        field["source"] = source
        if in_conflict:
            field["status_before_conflict"] = "user_reported"
        else:
            field["status"] = "user_reported"
        return history

    old, proposed = field["value"], field["proposed"]
    field.update(
        value=None, status="missing", source=None, confidence=None, previous_value=old, proposed=None,
    )
    field.pop("status_before_conflict", None)
    history.append(_history(old, None, "document", "document_deleted"))
    if proposed:  # the other side of the conflict is now the only claim
        status = "ocr_extracted" if proposed["source"] == "document" else "user_reported"
        _set_value(field, proposed["value"], status, proposed["source"], proposed["confidence"], at)
        history.append(_history(None, proposed["value"], proposed["source"], "set"))
    return history
