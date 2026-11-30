"""Required-field, document and consistency checks for a whole application."""
from __future__ import annotations

from . import family
from .messages import t
from .values import comparison_key, validate_value


def validate_application(fields: dict, documents: list[dict], service: dict, language: str) -> dict:
    missing_fields, conflicts, errors, warnings = [], [], [], []
    required_total = required_filled = 0

    for spec in service["fields"]:
        field_id, label = spec["id"], spec["label"][language]
        field = fields[field_id]
        value = field["value"]
        needed = family.names_needed(fields) if field_id == family.NAMES else None
        if spec["required"] and needed != 0:  # a family of one has no other names
            required_total += 1
            if value is None or (field_id == family.NAMES and family.names_missing(fields)):
                missing_fields.append(field_id)
            else:
                required_filled += 1
        if field["status"] == "needs_confirmation":
            conflicts.append(field_id)
        if value is None:
            continue
        _, error = validate_value(spec["type"], value, field_id)
        if error:
            errors.append({"field_id": field_id, "message": t(f"err_{error}", language, label=label)})
        if field["status"] != "needs_confirmation":
            key = comparison_key(value, spec["type"])
            if any(
                e["source"] == "document" and comparison_key(e["value"], spec["type"]) != key
                for e in field["evidence"]
            ):
                warnings.append({"field_id": field_id, "message": t("warn_differs", language, label=label)})

    received = {d["document_type"] for d in documents if d["status"] != "failed"}
    required_documents = [d["id"] for d in service["documents"] if d["required"]]
    missing_documents = [d for d in required_documents if d not in received]

    labels = {d["id"]: d["label"][language] for d in service["documents"]}
    for document in documents:
        if document["status"] == "needs_review":
            # A document warning has no field, so field_id carries the document type.
            warnings.append({
                "field_id": document["document_type"],
                "message": t(
                    "warn_needs_review", language,
                    label=labels.get(document["document_type"], document["document_type"]),
                    filename=document["filename"],
                ),
            })

    return {
        "ready": not (missing_fields or missing_documents or conflicts or errors),
        "missing_fields": missing_fields,
        "missing_documents": missing_documents,
        "conflicts": conflicts,
        "errors": errors,
        "warnings": warnings,
        "progress": {
            "required_total": required_total,
            "required_filled": required_filled,
            "documents_required": len(required_documents),
            "documents_received": len(required_documents) - len(missing_documents),
        },
    }
