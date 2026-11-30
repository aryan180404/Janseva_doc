"""Service schemas (JSON files in app/schemas). Requirements are draft placeholders."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"
ORDER = ("income_certificate", "domicile_certificate", "ration_card")


@lru_cache(maxsize=1)
def all_services() -> dict[str, dict]:
    return {
        service_id: json.loads((SCHEMA_DIR / f"{service_id}.json").read_text(encoding="utf-8"))
        for service_id in ORDER
    }


def get_service(service_id: str) -> dict | None:
    return all_services().get(service_id)


def field_specs(service: dict) -> dict[str, dict]:
    return {f["id"]: f for f in service["fields"]}


def document_types(service: dict) -> dict[str, dict]:
    return {d["id"]: d for d in service["documents"]}
