"""Safe image handling: verify uploads, normalise photos, rasterise page 1 of a PDF."""
from __future__ import annotations

import io
import threading
import warnings

import pypdfium2
from PIL import Image, ImageOps

MAX_PIXELS = 40_000_000
MAX_ENCODED_BYTES = 3 * 1024 * 1024  # comfortably inside Groq's request limit once base64 encoded


_PDFIUM = threading.Lock()  # PDFium is not thread-safe, and requests run in several threads


class ImageError(Exception):
    pass


def _open(content: bytes) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(content))
            if image.width * image.height > MAX_PIXELS:
                raise ImageError("The image is too large")
            image.load()
    except ImageError:
        raise
    except Exception:  # Pillow raises many types for damaged files
        raise ImageError("The image could not be read") from None
    return image


def verify_image(content: bytes) -> None:
    _open(content)


def _to_jpeg(image: Image.Image, longest_side: int) -> bytes:
    """Upright RGB JPEG without any metadata (EXIF can carry location)."""
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        image = background
    else:
        image = image.convert("RGB")
    image.thumbnail((longest_side, longest_side))
    for quality in (88, 75, 60, 45):
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=quality)
        if buffer.tell() <= MAX_ENCODED_BYTES:
            break
    return buffer.getvalue()


def to_jpeg(content: bytes, longest_side: int = 2000) -> bytes:
    return _to_jpeg(_open(content), longest_side)


def pdf_first_page_jpeg(content: bytes, longest_side: int = 2000) -> bytes:
    try:
        with _PDFIUM:
            document = pypdfium2.PdfDocument(content)
            try:
                page = document[0]
                width, height = page.get_size()
                scale = min(longest_side / max(width, height, 1), 4.0)
                # Copied, so the picture does not share PDFium's memory outside the lock.
                image = page.render(scale=scale).to_pil().copy()
            finally:
                document.close()
    except Exception:
        raise ImageError("The PDF could not be read") from None
    return _to_jpeg(image, longest_side)


def placeholder_photo() -> bytes:
    """The sample photograph: a plain card with text and no face."""
    from PIL import ImageDraw

    image = Image.new("RGB", (350, 450), "#d9dde3")
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 339, 439), outline="#6b7280", width=4)
    for row, line in enumerate(("SAMPLE PHOTOGRAPH", "NOT A REAL PERSON", "NO FACE")):
        draw.text((175, 195 + row * 30), line, fill="#374151", anchor="mm", font_size=22)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()
