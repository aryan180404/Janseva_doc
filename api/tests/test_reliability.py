"""Faults found in review: fonts on bare hosts, odd digits, long spellings, cache races, PDFium threads."""
import io
import threading
import time
from pathlib import Path

import httpx
import pypdfium2
import pytest
from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen.canvas import Canvas

from app import images, pdf
from app.english import English
from app.stores.cached import CachedStore

from .conftest import mock_client
from .test_pdf import generate

BUNDLED = Path(pdf.__file__).parent / "fonts" / "NotoSansDevanagari.ttf"


def test_a_host_without_system_fonts_uses_the_bundled_one(monkeypatch):
    real = Path.is_file
    monkeypatch.setattr(Path, "is_file", lambda self: self == BUNDLED and real(self))
    assert pdf.find_font() == BUNDLED


@pytest.mark.parametrize("language", ["en", "hi", "mr"])
def test_a_font_without_bold_works_for_every_pdf_not_only_the_first(make_api, tmp_path, language):
    api, first = generate(make_api, tmp_path, language, font_path=str(BUNDLED))
    assert first.status_code == 200, first.text
    second = api.client.post(f"/application/{api.id}/generate-pdf")
    assert second.status_code == 200, second.text
    content = api.client.get(f"/application/{api.id}/pdf").content
    assert "Aryan Sharma" in PdfReader(io.BytesIO(content)).pages[0].extract_text()


def test_register_never_names_an_unregistered_font():
    for _ in range(2):
        for name in pdf._register(BUNDLED):
            pdfmetrics.getFont(name)


@pytest.mark.parametrize("typed", ["²", "①"])
def test_an_odd_digit_is_an_invalid_value_not_a_crash(api, typed):
    api.create()
    response = api.client.patch(f"/application/{api.id}/fields", json={"fields": {"family_members_count": typed}})
    assert response.status_code == 200, response.text
    assert "family_members_count" in [e["field_id"] for e in response.json()["validation"]["errors"]]


def test_a_long_address_gets_its_english_spelling(api):
    api.create(language="hi")
    long = ("गाँव " * 100).strip()
    assert 400 < len(long) <= 500
    api.patch(address=long)

    def reply(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"address": "Village"}'}}]})

    English("key", "model", mock_client(reply)).fill(api.container.workspace, api.id)
    assert api.get()["fields"]["address"]["english"] == "Village"


class SlowStore:
    """A remote store whose reads can be held up while a write goes through."""

    name = "supabase"

    def __init__(self):
        self.record, self.documents = {"id": "A", "v": 1}, []
        self.during_read = None

    def _pause(self):
        action, self.during_read = self.during_read, None
        if action:
            action()

    def get_application(self, _):
        found = dict(self.record)
        self._pause()
        return found

    def list_documents(self, _):
        found = list(self.documents)
        self._pause()
        return found

    def update_application(self, record):
        self.record = dict(record)

    def add_document(self, meta, _content):
        self.documents.append(meta)


def test_a_slow_read_does_not_hide_a_newer_record():
    inner = SlowStore()
    store = CachedStore(inner)
    inner.during_read = lambda: store.update_application({"id": "A", "v": 2})
    store.get_application("A")
    assert store.get_application("A")["v"] == 2


def test_a_slow_read_does_not_hide_a_newer_document():
    inner = SlowStore()
    store = CachedStore(inner)
    inner.during_read = lambda: store.add_document({"id": "D"}, b"")
    store.list_documents("A")
    assert store.list_documents("A") == [{"id": "D"}]


def test_pdfium_is_never_used_by_two_threads_at_once(monkeypatch):
    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    canvas.drawString(50, 50, "x")
    canvas.save()
    active, most = 0, 0
    guard = threading.Lock()
    real = pypdfium2.PdfDocument

    def counted(content):
        nonlocal active, most
        with guard:
            active += 1
            most = max(most, active)
        time.sleep(0.05)
        with guard:
            active -= 1
        return real(content)

    monkeypatch.setattr(images.pypdfium2, "PdfDocument", counted)
    threads = [threading.Thread(target=images.pdf_first_page_jpeg, args=(buffer.getvalue(),)) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert most == 1
