"""The application copy: preferred language, then English, then next steps.

Devanagari needs real shaping (reordered matras, conjuncts, reph), so every string containing
Indic characters is shaped by HarfBuzz through ReportLab (uharfbuzz).
"""
from __future__ import annotations

import io
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

import uharfbuzz  # noqa: F401  - without it ReportLab would silently skip shaping
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .images import ImageError, to_jpeg
from .pdf_text import TEXT

IST = timezone(timedelta(hours=5, minutes=30))
PHOTO_WIDTH, PHOTO_HEIGHT = 35 * mm, 45 * mm
# Devanagari (and Nirmala), then common Linux and macOS locations of a Devanagari font.
FONT_CANDIDATES = (
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\mangal.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    str(Path(__file__).parent / "fonts" / "NotoSansDevanagari.ttf"),  # bundled, for hosts without fonts
)
_INDIC = re.compile("[\u0900-\u0dff\ua8e0-\ua8ff]")
_LOCK = threading.Lock()  # ReportLab's font registry and shaping caches are global


class PdfError(Exception):
    """The PDF cannot be produced correctly; usually a font problem."""


def find_font(configured: str = "") -> Path:
    if configured:
        path = Path(configured)
        if not path.is_file():
            raise PdfError("PDF_FONT_PATH does not point to a font file")
        return path
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return Path(candidate)
    raise PdfError("No Devanagari font was found. Set PDF_FONT_PATH to a TrueType font with Devanagari and Latin.")


def _register(path: Path) -> tuple[str, str]:
    """Returns (regular, bold) ReportLab font names."""
    key = re.sub(r"\W+", "_", str(path))
    regular, bold = f"{key}-R", f"{key}-B"
    registered = pdfmetrics.getRegisteredFontNames()
    if regular in registered:
        return regular, bold if bold in registered else regular  # not every font has a bold face
    try:
        face = TTFont(regular, str(path), subfontIndex=0, shapable=True)
        bold_face = None
        if path.suffix.lower() == ".ttc":
            try:
                candidate = TTFont(bold, str(path), subfontIndex=1, shapable=True)
                if b"Bold" in candidate.face.styleName:
                    bold_face = candidate
            except TTFError:
                pass
        else:
            sibling = path.with_name(path.name.replace("-Regular", "-Bold"))
            if sibling != path and sibling.is_file():
                bold_face = TTFont(bold, str(sibling), shapable=True)
    except (TTFError, OSError):
        raise PdfError("The PDF font could not be loaded (it must have TrueType outlines)") from None
    missing = [ch for ch in "Aaकि" if ord(ch) not in face.face.charToGlyph]
    if missing:
        raise PdfError("The PDF font must contain both Latin and Devanagari letters")
    pdfmetrics.registerFont(face)
    if bold_face is None:
        return regular, regular
    pdfmetrics.registerFont(bold_face)
    return regular, bold


class _Builder:
    def __init__(self, regular: str, bold: str):
        self.regular, self.bold = regular, bold

    def paragraph(self, text: str, size: float = 10.5, bold: bool = False, **extra) -> Paragraph:
        style = ParagraphStyle(
            "p",
            fontName=self.bold if bold else self.regular,
            fontSize=size,
            leading=size * 1.55,
            # Latin-only text is left unshaped so it stays searchable and copyable.
            shaping=1 if _INDIC.search(text) else 0,
            splitLongWords=1,
            **extra,
        )
        return Paragraph(escape(text).replace("\n", "<br/>"), style)

    def heading(self, text: str, size: float = 13) -> Paragraph:
        return self.paragraph(text, size, bold=True, spaceBefore=9, spaceAfter=5, keepWithNext=1)

    def table(self, rows: list[tuple[str, str]], width: float) -> Table:
        table = Table(
            [[self.paragraph(label, 10, bold=True), self.paragraph(value, 10.5)] for label, value in rows],
            colWidths=[width * 0.36, width * 0.64],
        )
        table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#b8b8b8")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f1f1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        return table

    def notice(self, texts: list[str], width: float) -> Table:
        box = Table([[self.paragraph(text, 10)] for text in texts], colWidths=[width])
        box.setStyle(
            TableStyle(
                [
                    ("BOX", (0, 0), (-1, -1), 1.2, colors.HexColor("#9a3412")),
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff7ed")),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        return box

    def checklist(self, items: list[str], width: float) -> Table:
        table = Table([["", self.paragraph(item)] for item in items], colWidths=[7 * mm, width - 7 * mm])
        commands = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]
        # An empty box to tick; drawn, so no checkbox glyph is needed in the font.
        box = Table([[""]], colWidths=[3.5 * mm], rowHeights=[3.5 * mm])
        box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, colors.black)]))
        for row in range(len(items)):
            table._cellvalues[row][0] = box
        commands.append(("LEFTPADDING", (0, 0), (0, -1), 0))
        table.setStyle(TableStyle(commands))
        return table


def _details(build: _Builder, application: dict, service: dict, language: str, width: float) -> list:
    story = []
    for section in service["sections"]:
        rows = [
            (
                spec["label"][language],
                (language == "en" and application["fields"][spec["id"]].get("english"))
                or application["fields"][spec["id"]]["value"]
                or TEXT[language]["not_provided"],
            )
            for spec in service["fields"]
            if spec["section"] == section["id"]
        ]
        if rows:
            story += [build.heading(section["label"][language], 11.5), build.table(rows, width)]
    return story


def _photograph(content: bytes) -> Image:
    """Fitted inside a passport-sized box, upright and without metadata."""
    try:
        jpeg = to_jpeg(content, longest_side=900)
    except ImageError:
        raise PdfError("The photograph could not be read; upload it again") from None
    image = Image(io.BytesIO(jpeg))
    scale = min(PHOTO_WIDTH / image.imageWidth, PHOTO_HEIGHT / image.imageHeight)
    image.drawWidth, image.drawHeight = image.imageWidth * scale, image.imageHeight * scale
    return image


def render(application: dict, service: dict, font_path: str = "", photograph: bytes | None = None) -> bytes:
    """``application`` is the public Application dict. Values are printed as stored."""
    path = find_font(font_path)
    with _LOCK:
        regular, bold = _register(path)
        return _render(_Builder(regular, bold), application, service, photograph)


def _render(build: _Builder, application: dict, service: dict, photograph: bytes | None) -> bytes:
    language = application["language"]
    languages = [language] if language == "en" else [language, "en"]
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=22 * mm, bottomMargin=18 * mm,
        title=f"{application['id']} application copy", author="JanSeva AI prototype",
    )
    width = document.width
    prepared = datetime.now(IST).strftime("%d-%m-%Y")

    story: list = []
    for index, lang in enumerate(languages, 1):
        text = TEXT[lang]
        if index > 1:
            story.append(PageBreak())
        heading = f"{text['details']} ({text['language_name']})"
        if language != "en":
            heading = f"{text['part'].format(number=index)} — {heading}"
        summary = [
            (text["application_id"], application["id"]),
            (text["service"], service["name"][lang]),
            (text["prepared_on"], prepared),
        ]
        if photograph and index == 1:
            side = PHOTO_WIDTH + 5 * mm
            top = Table(
                [[build.table(summary, width - side), _photograph(photograph)]],
                colWidths=[width - side, side],
            )
            top.setStyle(
                TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                        ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ]
                )
            )
        else:
            top = build.table(summary, width)
        story += [
            build.paragraph(text["title"].format(service=service["name"][lang]), 16, bold=True, spaceAfter=6),
            build.notice([text["notice"]], width),
            Spacer(1, 8),
            top,
            build.heading(heading),
            *_details(build, application, service, lang, width),
        ]

    story.append(PageBreak())
    for lang in languages:
        text = TEXT[lang]
        heading = text["next_steps"]
        if language != "en":
            heading = f"{text['part'].format(number=3)} — {heading} ({text['language_name']})"
        documents = [d["label"][lang] for d in service["documents"] if d["required"]]
        story += [
            build.heading(heading),
            build.notice([text["state"], text["banner"]], width),
            Spacer(1, 8),
            *[build.paragraph(f"{n}. {step}") for n, step in enumerate(text["steps"], 1)],
            build.heading(text["checklist"], 11.5),
            build.checklist(documents, width),
            Spacer(1, 12),
        ]

    def decorate(canvas, doc) -> None:
        canvas.saveState()
        page_width, page_height = A4
        y = page_height - 7 * mm
        for lang in languages:
            # Drawn as a Paragraph: canvas.drawString(shaping=True) misplaces matras and conjuncts.
            banner = build.paragraph(
                TEXT[lang]["banner"], 9, bold=True, alignment=TA_CENTER, textColor=colors.HexColor("#9a3412")
            )
            _, height = banner.wrapOn(canvas, doc.width, 20 * mm)
            y -= height
            banner.drawOn(canvas, doc.leftMargin, y)
        canvas.setFont(build.regular, 8)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(18 * mm, 10 * mm, application["id"])
        canvas.drawRightString(page_width - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()
