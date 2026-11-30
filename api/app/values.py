"""Type validation and canonical comparison of a single field value."""
from __future__ import annotations

import re
import unicodedata

from . import normalize

MAX_TEXT = {"text": 200, "textarea": 500}
MAX_YEARS = 120
MAX_MEMBERS = 50


def clean_text(value: str, multiline: bool = False) -> str:
    value = unicodedata.normalize("NFC", value)
    value = "".join(ch for ch in value if ch in "\n‌‍" or not unicodedata.category(ch).startswith("C"))
    if not multiline:
        value = value.replace("\n", " ")
    value = re.sub(r"[^\S\n]+", " ", value)
    value = re.sub(r"\s*\n\s*", "\n", value)
    return value.strip()


def validate_value(field_type: str, raw: str, field_id: str = "") -> tuple[str, str | None]:
    """Return (canonical value, None) or (cleaned input, error code)."""
    value = clean_text(raw, multiline=field_type == "textarea")
    if not value:
        return value, "empty"
    if field_type in MAX_TEXT:
        if len(value) > MAX_TEXT[field_type]:
            return value, "too_long"
        if not any(ch.isalnum() for ch in value):
            return value, "text"
        return value, None
    parsers = {
        "date": normalize.parse_date,
        "number": normalize.parse_number,
        "phone": normalize.parse_phone,
        "pincode": normalize.parse_pincode,
    }
    canonical = parsers[field_type](value)
    if canonical is None:
        return value, field_type
    if field_id == "years_of_residence" and int(canonical) > MAX_YEARS:
        return value, "years"
    if field_id == "family_members_count" and not 1 <= int(canonical) <= MAX_MEMBERS:
        return value, "members"
    return canonical, None


def comparison_key(value: str, field_type: str) -> str:
    if field_type not in MAX_TEXT:
        canonical, error = validate_value(field_type, value)
        if error is None:
            return canonical
    return normalize.text_key(value)
