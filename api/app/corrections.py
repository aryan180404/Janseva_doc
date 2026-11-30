"""Spoken corrections: "my name is Asha, not Usha", "five members instead of four", "change my name", "go back"."""
from __future__ import annotations

import re

from . import family
from .normalize import nfc, text_key

_INSTEAD = re.compile(
    nfc(r"^(?P<new>.+?)[\s,]+(?:and\s+)?(?:not|instead of|rather than)\s+(?P<old>.+)$"
        r"|^(?P<old2>.+?)\s+(?:की जगह|के बजाय|च्या ऐवजी|ऐवजी|नहीं|नाही)[\s,]+(?P<new2>.+)$"),
    re.IGNORECASE,
)
_WANTS_CHANGE = re.compile(
    nfc(r"\b(?:change|correct|edit|fix|redo|wrong|mistake|incorrect|update)\b"
        r"|बदल|गलत|ग़लत|सुधार|ठीक कर|चुक|चूक|दुरुस्त"),
    re.IGNORECASE,
)
_GO_BACK = re.compile(
    nfc(r"\b(?:go back|previous (?:one|question|answer)|last (?:one|answer)|redo(?: (?:that|it|this))?|that(?:'s| is) wrong"
        r"|i made a mistake)\b|पीछे जा|पिछला (?:जवाब|उत्तर|सवाल)|फिर से बता|मागे जा|मागचा|मागील|पुन्हा सांग"),
    re.IGNORECASE,
)
_OWN_NAME = re.compile(nfc(r"\bmy (?:full |own )?name\b|मेरा (?:पूरा )?नाम|मुखिया का नाम|माझे नाव|माझं नाव|प्रमुखाचे नाव"), re.IGNORECASE)
_PLAIN = {"full_name", "guardian_name", "district", "occupation", "place_of_birth"}


def wants_change(message: str) -> bool:
    return bool(_WANTS_CHANGE.search(nfc(message)) or _GO_BACK.search(nfc(message)))


def wants_back(message: str) -> bool:
    return bool(_GO_BACK.search(nfc(message)))


def about_own_name(message: str) -> bool:
    return bool(_OWN_NAME.search(nfc(message)))


def kept_part(field_id: str, value: str) -> str:
    """ "Asha, not Usha" is Asha. Only for short values, where "not" cannot be part of the answer."""
    if field_id not in _PLAIN:
        return value
    found = _INSTEAD.match(nfc(value))
    return found.group("new").strip(" ,.") if found and found.group("new") else value


def swap_member(fields: dict, message: str) -> str | None:
    """The list of names with one replaced, for "Ram instead of Sham" when Sham is on it."""
    names = family.split_names(fields[family.NAMES]["value"])
    found = _INSTEAD.match(nfc(message).strip(" .।"))
    if not names or not found:
        return None
    old = text_key(found.group("old") or found.group("old2"))
    new = found.group("new") or found.group("new2")
    new = re.sub(nfc(r"^(?:no,?\s+)?(?:it(?:'s| is)|the name is|member \w+ is|change it to|नाम)\s+"), "", new.strip(" ,.।"), flags=re.IGNORECASE)
    new = re.sub(nfc(r"\s+(?:है|आहे|हैं)$"), "", new)
    for index, name in enumerate(names):
        if text_key(name) == old and new:
            names[index] = new
            return ", ".join(names)
    return None