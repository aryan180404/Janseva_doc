"""Extractor interface and the gate every extracted value must pass."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .. import aadhaar
from ..values import validate_value


@dataclass
class Extraction:
    fields: dict[str, str] = field(default_factory=dict)  # canonical, validated values
    # "answer", "yes", "no", "choose_current", "choose_proposed" or "unclear"
    intent: str = "unclear"
    acknowledgement: str | None = None
    clarification: str | None = None
    engine: str = "rules"
    note: str | None = None


class Extractor(Protocol):
    provider: str
    model: str | None

    def extract(
        self, message: str, language: str, pending_field_id: str | None, service: dict, stage: str = "collecting"
    ) -> Extraction:
        """``message`` must already have Aadhaar numbers removed."""
        ...


def accept_fields(raw: dict, specs: dict[str, dict]) -> dict[str, str]:
    """Keep only known field ids whose value is valid for the field type."""
    accepted: dict[str, str] = {}
    for field_id, value in raw.items():
        spec = specs.get(field_id)
        if spec is None or isinstance(value, bool) or not isinstance(value, (str, int, float)):
            continue
        text = aadhaar.redact(str(value))
        if aadhaar.only_placeholder(text):
            continue
        canonical, error = validate_value(spec["type"], text, field_id)
        if error is None:
            accepted[field_id] = canonical
    return accepted
