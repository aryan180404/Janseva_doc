"""The application copy: shaping, fonts, content."""
import io
from pathlib import Path

import pytest
import reportlab
from pypdf import PdfReader
from reportlab.pdfbase.ttfonts import shapeStr

from app import pdf
from app.config import Settings

from .conftest import RATION_VALUES


def has_devanagari_font() -> bool:
    try:
        pdf.find_font()
        return True
    except pdf.PdfError:
        return False


needs_font = pytest.mark.skipif(not has_devanagari_font(), reason="no Devanagari font on this machine")


@needs_font
def test_devanagari_is_shaped_not_just_present():
    regular, bold = pdf._register(pdf.find_font())
    for font in (regular, bold):
        # the short i matra is drawn before its consonant
        reordered = shapeStr("कि", font, 12)
        assert len(reordered) == 2 and reordered[1] == "क"
        # conjuncts and reph become different glyphs rather than a visible virama
        for word in ("क्ष", "श्री", "प्रमाणपत्र", "र्य"):
            shaped = shapeStr(word, font, 12)
            assert len(shaped) < len(word) and "्" not in shaped, word
    builder = pdf._Builder(regular, bold)
    assert builder.paragraph("प्रमाणपत्र").style.shaping == 1
    assert builder.paragraph("Certificate").style.shaping == 0  # stays searchable


def generate(make_api, tmp_path, language, font_path="", **values):
    api = make_api(Settings(data_dir=tmp_path / "data", pdf_font_path=font_path))
    api.create("ration_card", language)
    api.patch(**{**RATION_VALUES, **values})
    api.sample("residence_matching")
    api.sample("photograph_sample")
    api.client.post(f"/application/{api.id}/confirm")
    if api.get()["status"] != "confirmed":
        for field_id in api.get()["validation"]["conflicts"]:
            api.client.post(f"/application/{api.id}/fields/{field_id}/resolve", json={"choice": "current"})
        api.client.post(f"/application/{api.id}/confirm").raise_for_status()
    return api, api.client.post(f"/application/{api.id}/generate-pdf")


@needs_font
@pytest.mark.parametrize("language", ["hi", "mr", "en"])
def test_parts_by_language(make_api, tmp_path, language):
    api, response = generate(make_api, tmp_path, language)
    assert response.status_code == 200, response.text
    reader = PdfReader(io.BytesIO(api.client.get(f"/application/{api.id}/pdf").content))
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert "Aryan Sharma" in text and api.id in text and "Verification pending" in text
    assert len(reader.pages) == (2 if language == "en" else 3)
    assert ("Part 2" in text and "Part 3" in text) == (language != "en")
    assert len(reader.pages[0].images) == 1
    assert not any(word in text.lower() for word in ("police", "appointment", "office at"))


@needs_font
def test_markup_in_values_is_printed_literally(make_api, tmp_path):
    api, response = generate(make_api, tmp_path, "en", full_name='<b>Ravi</b> & "Sons"')
    assert response.status_code == 200
    content = api.client.get(f"/application/{api.id}/pdf").content
    assert "<b>Ravi</b>" in PdfReader(io.BytesIO(content)).pages[0].extract_text()


@pytest.mark.parametrize(
    "font_path,message",
    [
        ("Z:/no/such/font.ttf", "PDF_FONT_PATH"),
        (str(Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"), "Latin and Devanagari"),
    ],
)
def test_unusable_font_is_an_error_not_blank_boxes(make_api, tmp_path, font_path, message):
    _, response = generate(make_api, tmp_path, "hi", font_path=font_path)
    assert response.status_code == 503 and message in response.json()["detail"]
