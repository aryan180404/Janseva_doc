"""Upload checks: extension, size, content, safe names, Aadhaar removal."""
from __future__ import annotations

import codecs
import hashlib
import re
import unicodedata
from dataclasses import dataclass

from . import aadhaar
from .images import ImageError, verify_image

MAX_BYTES = 10 * 1024 * 1024
MIME_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".txt": "text/plain",
}
_SIGNATURES = {
    ".pdf": b"%PDF-",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
}
MAX_NAME = 100
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")


class UploadError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class CheckedFile:
    filename: str  # safe to display; may contain non-ASCII letters
    storage_name: str  # ASCII only, for disk and object keys
    mime_type: str
    content: bytes  # .txt content has Aadhaar numbers removed
    sha256: str  # of the stored bytes, so nothing derived from a removed number is kept


def _extension(name: str) -> str:
    dot = name.rfind(".")
    return name[dot:].lower() if dot >= 0 else ""


def safe_filename(name: str) -> str:
    name = unicodedata.normalize("NFC", name or "").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if not unicodedata.category(ch).startswith("C"))
    name = aadhaar.redact(name)
    name = re.sub(r'[<>:"|?*;]', "_", name)
    name = " ".join(name.split()).strip(" .")
    extension = _extension(name)
    stem = name[: len(name) - len(extension)].strip(" .") or "document"
    return stem[: MAX_NAME - len(extension)] + extension


def ascii_name(filename: str) -> str:
    extension = _extension(filename)
    stem = filename[: len(filename) - len(extension)]
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_-") or "file"
    return stem + re.sub(r"[^a-z.]", "", extension)


def check_upload(name: str, content: bytes, document_type: str = "") -> CheckedFile:
    extension = _extension(safe_filename(name))
    original_extension = _extension((name or "").strip(" ."))
    if original_extension not in MIME_TYPES or extension != original_extension:
        raise UploadError("Only .pdf, .jpg, .jpeg, .png and .txt files are accepted")
    if document_type == "photograph" and extension not in IMAGE_EXTENSIONS:
        raise UploadError("A photograph must be a .jpg, .jpeg or .png image")
    if not content:
        raise UploadError("The file is empty")
    if len(content) > MAX_BYTES:
        raise UploadError("The file is larger than 10 MB", 413)

    if extension == ".txt":
        if content.startswith(tuple(_SIGNATURES.values())) or b"\x00" in content:
            raise UploadError("The file content is not plain text")
        try:
            text = content.removeprefix(codecs.BOM_UTF8).decode("utf-8")
        except UnicodeDecodeError:
            raise UploadError("Text files must be UTF-8 encoded") from None
        content = aadhaar.redact(text).encode("utf-8")
    elif not content.startswith(_SIGNATURES[extension]):
        raise UploadError(f"The file content does not match the {extension} extension")
    elif extension in IMAGE_EXTENSIONS:
        try:
            verify_image(content)
        except ImageError as error:
            raise UploadError(str(error)) from None

    filename = safe_filename(name)
    return CheckedFile(
        filename=filename,
        storage_name=ascii_name(filename),
        mime_type=MIME_TYPES[extension],
        content=content,
        sha256=hashlib.sha256(content).hexdigest(),
    )
