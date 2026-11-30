"""Aadhaar removal (amendment 6): the number is never stored, not even masked.

Detected: 12 digits, first digit 2-9, unbroken or grouped 4-4-4. ``\\d`` also matches
Devanagari digits. A leading "+" marks a phone number (+91 mobiles), not an Aadhaar.
"""
from __future__ import annotations

import re

PLACEHOLDER = "[Aadhaar removed]"

_FIRST = "[2-9\u0968-\u096f]"
_SEP = "[ \\t\u00a0.\\-\u2013\u2014]{1,3}"
_STRICT = re.compile(
    rf"(?<![\d+])(?:{_FIRST}\d{{11}}|{_FIRST}\d{{3}}{_SEP}\d{{4}}{_SEP}\d{{4}})(?!\d)"
)
# Extra net for speech-to-text output ("2 3 4 5 ..."), applied only when Aadhaar is mentioned.
_LOOSE = re.compile(rf"(?<![\d+]){_FIRST}(?:[ \t.\-]{{0,2}}\d){{11}}(?!\d)")
_MENTION = re.compile("aa?dh?aa?r|uidai|\u0906\u0927\u093e\u0930", re.IGNORECASE)


def redact(text: str) -> str:
    if not text:
        return text
    text = _STRICT.sub(PLACEHOLDER, text)
    if _MENTION.search(text):
        text = _LOOSE.sub(PLACEHOLDER, text)
    return text


def only_placeholder(value: str) -> bool:
    """True when nothing meaningful is left once the placeholder is taken out."""
    if PLACEHOLDER not in value:
        return False
    rest = value.replace(PLACEHOLDER, " ")
    rest = _MENTION.sub(" ", rest)
    rest = re.sub(r"\b(?:my|number|no|card|is)\b|नंबर|क्रमांक|मेरा|माझा|है|आहे", " ", rest, flags=re.IGNORECASE)
    return not any(ch.isalnum() for ch in rest)
