"""Which fields a document may fill, and the stand-in that reads ``key: value`` text files.

Images and PDFs are read by the Groq vision model (vision.py) when it is enabled.
"""
from __future__ import annotations

from . import aadhaar
from .normalize import text_key
from .values import validate_value

# Which fields each document type may fill (amendments v0.3).
ALLOWED_FIELDS = {
    "residence_proof": ("full_name", "date_of_birth", "address", "pincode"),
    "photograph": (),
}

_ALIASES = {
    "full_name": ("full name", "name", "applicant name", "नाम", "पूरा नाम", "नाव"),
    "date_of_birth": ("date of birth", "dob", "birth date", "जन्म तिथि", "जन्मतारीख"),
    "address": ("address", "current address", "पता", "पत्ता"),
    "pincode": ("pincode", "pin code", "pin", "postal code", "पिन कोड"),
}
_KEYS = {text_key(alias): field_id for field_id, aliases in _ALIASES.items() for alias in (*aliases, field_id)}


MAX_LENGTH = {"full_name": 100, "date_of_birth": 40, "address": 300, "pincode": 10}


def accept_document_values(raw: dict, document_type: str, specs: dict[str, dict]) -> dict[str, str]:
    """The only gate for values taken from a document: allowed field, sane length, valid type."""
    accepted: dict[str, str] = {}
    for field_id in ALLOWED_FIELDS.get(document_type, ()):
        value = raw.get(field_id)
        if field_id == "pincode" and type(value) is int:
            value = str(value)
        if field_id not in specs or not isinstance(value, str):
            continue
        value = aadhaar.redact(value.strip())
        if not value or len(value) > MAX_LENGTH[field_id] or aadhaar.only_placeholder(value):
            continue
        canonical, error = validate_value(specs[field_id]["type"], value, field_id)
        if error is None:
            accepted[field_id] = canonical
    return accepted


def read_fields(text: str, document_type: str, specs: dict[str, dict]) -> dict[str, str]:
    """Canonical values for fields this document type may fill and the service has."""
    found: dict[str, str] = {}
    for line in aadhaar.redact(text).splitlines():
        key, separator, raw = line.replace("：", ":").partition(":")
        field_id = _KEYS.get(text_key(key)) if separator else None
        if field_id and field_id not in found:
            found.update(accept_document_values({field_id: raw.strip().strip('"“”')}, document_type, specs))
    return found
