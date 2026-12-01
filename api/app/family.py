"""A family of n has n-1 members besides the head, so that many names are asked for, one at a time."""
from __future__ import annotations

import re

from .normalize import text_key

COUNT, NAMES = "family_members_count", "family_member_names"
_SPLIT = re.compile(r"[,;\n]|\s(?:and|और|आणि|व|तथा)\s", re.IGNORECASE)


def split_names(value: str | None) -> list[str]:
    return [name.strip(" .।") for name in _SPLIT.split(value or "") if name.strip(" .।")]


def names_needed(fields: dict) -> int | None:
    """How many names complete the list, or None when the family size is not known yet."""
    count = (fields.get(COUNT) or {}).get("value")
    return max(int(count) - 1, 0) if count and count.isdecimal() else None


def names_missing(fields: dict) -> bool:
    needed = names_needed(fields)
    have = len(split_names((fields.get(NAMES) or {}).get("value")))
    return have == 0 if needed is None else have < needed


def add_names(fields: dict, said: str) -> str:
    """The list with what was just said added, without the head of the family or repeats."""
    names = split_names(fields[NAMES]["value"])
    known = {text_key(name) for name in names} | {text_key(fields["full_name"]["value"] or "")}
    for name in split_names(said):
        if text_key(name) not in known:
            known.add(text_key(name))
            names.append(name)
    return ", ".join(names)