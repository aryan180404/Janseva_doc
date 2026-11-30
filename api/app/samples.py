"""Built-in synthetic documents. None of these describe a real person or record."""
from __future__ import annotations

from .images import placeholder_photo

_HEADER = "SYNTHETIC SAMPLE - NOT A REAL DOCUMENT\n"


def _text(*lines: str) -> bytes:
    return (_HEADER + "\n".join(lines) + "\n").encode("utf-8")


def _sample(sample_id: str, document_type: str, label: str, filename: str, content: bytes) -> dict:
    return {
        "id": sample_id, "document_type": document_type, "label": label, "filename": filename, "content": content,
    }


SAMPLES = {
    s["id"]: s
    for s in (
        _sample(
            "residence_matching", "residence_proof", "Residence proof (Pune 411001)", "residence_matching.txt",
            _text("Name: Aryan Sharma", "Date of Birth: 1998-08-15", "Address: Pune", "Pincode: 411001"),
        ),
        _sample(
            "residence_old_address", "residence_proof", "Residence proof with old address (Nashik 422001)",
            "residence_old_address.txt",
            _text("Name: Aryan Sharma", "Date of Birth: 1998-08-15", "Address: Nashik", "Pincode: 422001"),
        ),
        _sample(
            "photograph_sample", "photograph", "Sample photograph (placeholder, no face)",
            "photograph_sample.png", placeholder_photo(),
        ),
    )
}
