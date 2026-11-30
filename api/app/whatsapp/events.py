"""WATI "message received" webhook payloads (docs.wati.io/reference/message-received).

Only messages sent by a citizen are handled: eventType "message" (or "message_bsuid") with
owner false. Status events have other eventType values and our own messages have owner true.
A file is fetched later by message id. The docs do not define the contents of "data" for media,
so it is not read. WATI documents no webhook signature; the secret in the URL is the only check.
Aadhaar numbers are removed here, before anything is persisted.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .. import aadhaar
from ..values import clean_text

INBOUND_EVENTS = ("message", "message_bsuid")


@dataclass(frozen=True)
class Inbound:
    message_id: str  # WhatsApp message id, used to drop repeats
    wa_id: str  # sender's number with country code
    kind: str  # "text", "image", "document" or "other"
    text: str = ""  # message text, or the caption of a file
    wati_id: str = ""  # WATI's own id for the message

    def to_dict(self) -> dict:
        return asdict(self)


def _string(value, limit: int) -> str:
    return value[:limit] if isinstance(value, str) else ""


def parse(payload: dict) -> Inbound | None:
    if payload.get("eventType") not in INBOUND_EVENTS or payload.get("owner") is not False:
        return None
    wati_id = _string(payload.get("id"), 200)
    message_id = _string(payload.get("whatsappMessageId"), 300) or wati_id
    wa_id = _string(payload.get("waId"), 20).lstrip("+")
    if not message_id or not re.fullmatch(r"\d{10,15}", wa_id):
        return None
    kind = payload.get("type")
    if kind not in ("text", "image", "document"):
        kind = "other"
    text = aadhaar.redact(clean_text(_string(payload.get("text"), 4000)))[:2000]
    return Inbound(message_id, wa_id, kind, text, wati_id)
