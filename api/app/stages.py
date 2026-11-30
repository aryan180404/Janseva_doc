"""Conversation stage, the question that belongs to it, and how it is said aloud.

The *signature* identifies exactly what was asked, including the values read out. A yes or a
first/second is only acted on when the signature the citizen was asked still matches.
"""
from __future__ import annotations

import hashlib
import json
import re

from . import family, natural, services
from .messages import MONTHS, t
from .values import validate_value

LONG_TEXT = 150


def stage_of(status: str, validation: dict) -> str:
    if status == "confirmed":
        return "confirmed"
    # Documents can arrive at any time; a mismatch is raised once the questions are done.
    if validation["missing_fields"] or validation["errors"]:
        return "collecting"
    if validation["conflicts"]:
        return "resolving"
    if validation["missing_documents"]:
        return "documents"
    return "review"


def pending_field(stage: str, validation: dict, service: dict) -> str | None:
    if stage == "resolving":
        return validation["conflicts"][0]
    if stage == "collecting":
        wanted = set(validation["missing_fields"]) | {e["field_id"] for e in validation["errors"]}
        return next((f["id"] for f in service["fields"] if f["id"] in wanted), None)
    return None


def _group_indian(number: str) -> str:
    if len(number) <= 3:
        return number
    head, tail = number[:-3], number[-3:]
    head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
    return f"{head},{tail}"


def spoken(value: str, spec: dict, language: str) -> str:
    """A value formatted so that text-to-speech reads it sensibly."""
    field_type = spec["type"]
    if validate_value(field_type, value, spec["id"])[1] is None:
        if field_type == "date":
            year, month, day = value.split("-")
            return f"{int(day)} {MONTHS[language][int(month) - 1]} {year}"
        if field_type == "number" and spec["id"] == "annual_family_income":
            return _group_indian(value) + (" rupees" if language == "en" else " रुपये")
        if field_type == "phone":
            return f"{value[:5]} {value[5:]}"
        if field_type == "pincode":
            return " ".join(value)
    if spec["id"] == "family_member_names":
        names = [n for n in re.split(r"[,;\n]|\s(?:and|और|आणि|व)\s", value) if n.strip()]
        if len(names) > 1:
            return t("names_count", language, count=len(names))
    value = " ".join(value.split())
    return value if len(value) <= LONG_TEXT else value[:LONG_TEXT].rstrip() + "…"


def signature(application) -> str:
    validation = application.validation()
    stage = stage_of(application.record["status"], validation)
    pending = pending_field(stage, validation, application.service)
    if stage == "collecting":
        bad = any(e["field_id"] == pending for e in validation["errors"])
        if pending == family.NAMES:
            pending += f":{len(family.split_names(application.fields[family.NAMES]['value']))}"
        return f"collecting:{pending}" + (":invalid" if bad else "")
    if stage == "documents":
        return f"documents:{validation['missing_documents'][0]}"
    if stage == "confirmed":
        return "confirmed"
    if stage == "resolving":
        field = application.fields[pending]
        content = [pending, field["value"], field["proposed"]["value"]]
    else:
        content = [
            [application.fields[f["id"]]["value"] for f in application.service["fields"]],
            sorted(d["id"] for d in application.documents),
        ]
    digest = hashlib.sha256(json.dumps(content, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    return f"{stage}:{digest}"


def prompt(application, again: bool = False) -> str:
    """The deterministic question for the current stage. ``again`` gives the short re-ask."""
    language = application.language
    validation = application.validation()
    stage = stage_of(application.record["status"], validation)
    specs = services.field_specs(application.service)
    documents = services.document_types(application.service)
    pending = pending_field(stage, validation, application.service)

    if stage == "confirmed":
        return t("confirmed", language)
    if stage == "resolving":
        field, spec = application.fields[pending], specs[pending]
        values = {
            "current": spoken(field["value"], spec, language),
            "proposed": spoken(field["proposed"]["value"], spec, language),
        }
        if again:
            return t("ask_conflict_again", language, **values)
        return t("ask_conflict", language, label=spec["label"][language], **values)
    if stage == "collecting":
        question = natural.question(application.service["id"], specs[pending], language)
        needed = family.names_needed(application.fields) if pending == family.NAMES else None
        if needed:
            have = len(family.split_names(application.fields[pending]["value"]))
            question = natural.member(have + 1, needed, language)
        error = next((e["message"] for e in validation["errors"] if e["field_id"] == pending), None)
        return f"{error} {question}" if error else question
    if stage == "documents":
        return t("ask_document", language, label=documents[validation["missing_documents"][0]]["label"][language])

    if again:
        return t("review_question", language)
    parts = [t("review_intro", language)]
    for spec in application.service["fields"]:
        value = application.fields[spec["id"]]["value"]
        if value is not None:
            label = re.sub(r"\s*\(₹\)", "", spec["label"][language])
            parts.append(f"{label}: {spoken(value, spec, language).rstrip('.।…')}.")
    received = {d["document_type"] for d in application.documents if d["status"] != "failed"}
    items = ", ".join(d["label"][language] for d in application.service["documents"] if d["id"] in received)
    if items:
        parts.append(t("review_documents", language, items=items))
    parts.append(t("review_question", language))
    return " ".join(parts)
