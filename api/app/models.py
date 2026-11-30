"""Request bodies."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

Language = Literal["en", "hi", "mr"]


class CreateApplication(BaseModel):
    service_id: str
    language: Language
    consent: Any = None  # only the JSON value true is consent


class PatchFields(BaseModel):
    fields: dict[str, str]


class NextQuestion(BaseModel):
    application_id: str
    text: str
    channel: Literal["voice", "text"]


class Resolve(BaseModel):
    choice: Literal["current", "proposed", "custom"]
    value: str | None = None
    note: str | None = None


class ApplicationRef(BaseModel):
    application_id: str


class SampleRequest(BaseModel):
    application_id: str
    sample_id: str


class ExtractRequest(BaseModel):
    application_id: str
    document_id: str


class SpeakRequest(BaseModel):
    text: str
    language: Language
