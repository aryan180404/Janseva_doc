"""Faults that made the hosted call slow or lose its voice."""
import threading

import httpx
import pytest

from app import voice as voice_module
from app.config import load_settings
from app.http import Client
from app.stores import StoreError
from app.workspace import Workspace

from .test_elevenlabs import voice_with


class RemoteStore:
    """Answers a read only once both reads are under way, as a far-away store would allow."""

    name = "supabase"

    def __init__(self, record):
        self.record, self.both = record, threading.Barrier(2, timeout=5)

    def get_application(self, _):
        self.both.wait()
        return self.record

    def list_documents(self, _):
        self.both.wait()
        return []


def test_the_two_reads_of_a_remote_store_run_together(api):
    api.create()
    record = api.container.workspace.store.get_application(api.id)
    loaded = Workspace(lambda: RemoteStore(record), cache=False).load(api.id)
    assert loaded.id == api.id and loaded.documents == []


def test_a_failed_document_read_is_still_reported(api):
    api.create()
    store = RemoteStore(api.container.workspace.store.get_application(api.id))

    def fail(_):
        store.both.wait()
        raise StoreError("no")

    store.list_documents = fail
    with pytest.raises(StoreError):
        Workspace(lambda: store, cache=False).load(api.id)


@pytest.mark.parametrize("status", [429, 503])
def test_a_momentary_refusal_does_not_lose_the_voice(monkeypatch, status):
    monkeypatch.setattr(voice_module, "ELEVEN_RETRY_SECONDS", 0)
    answers = [httpx.Response(status), httpx.Response(200, content=b"ID3mp3")]
    assert voice_with(lambda request: answers.pop(0)).speak("hello", "en") == b"ID3mp3"
    answers = [httpx.Response(status), httpx.Response(200, json={"text": "Asha"})]
    assert voice_with(lambda request: answers.pop(0))._eleven_stt(b"RIFF", "en") == "Asha"


def test_a_wrong_key_is_not_tried_twice():
    seen = []
    voice_with(lambda request: seen.append(1) or httpx.Response(401))._eleven_tts("hello")
    assert len(seen) == 1


def stale_once():
    calls = []

    def handler(request):
        calls.append(request.method)
        if len(calls) == 1:
            raise httpx.RemoteProtocolError("Server disconnected", request=request)
        return httpx.Response(200)

    return calls, httpx.MockTransport(handler)


def test_a_kept_connection_that_has_gone_is_replaced():
    calls, transport = stale_once()
    assert Client(transport=transport).get("https://x.test").status_code == 200
    assert len(calls) == 2


def test_database_inserts_are_never_repeated():
    calls, transport = stale_once()
    with pytest.raises(httpx.RemoteProtocolError):
        Client(transport=transport).post("https://x.test", json={})
    assert len(calls) == 1


def test_a_repeated_upload_sends_the_whole_file_again():
    bodies = []

    def handler(request):
        bodies.append(request.read())
        if len(bodies) == 1:
            raise httpx.ReadError("reset", request=request)
        return httpx.Response(200)

    Client(transport=httpx.MockTransport(handler), repeat_posts=True).post(
        "https://x.test", files={"file": ("a.wav", b"audio", "audio/wav")}
    )
    assert bodies[0] == bodies[1] and b"audio" in bodies[1]


@pytest.mark.parametrize("value", ["openai/gpt-oss-120b", "GROQ_MODEL=openai/gpt-oss-120b", " GROQ_MODEL= openai/gpt-oss-120b "])
def test_a_whole_line_pasted_as_a_setting_still_works(monkeypatch, tmp_path, value):
    monkeypatch.setenv("GROQ_MODEL", value)
    assert load_settings(tmp_path / "none").groq_model == "openai/gpt-oss-120b"
