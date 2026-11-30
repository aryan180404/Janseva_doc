"""Shared fixtures. No test may reach a real network service."""
from __future__ import annotations

import io
import wave

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Real transports are disabled; mocked clients use httpx.MockTransport."""

    def refuse(self, request):
        if request.url.host in ("127.0.0.1", "localhost"):
            raise httpx.ConnectError("no local services in tests", request=request)
        raise AssertionError(f"a test tried to reach {request.url.host}")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


def mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def png_bytes(color: str = "red", size=(60, 80)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "PNG")
    return buffer.getvalue()


def wav_bytes(seconds: float = 1.0, rate: int = 16000, channels: int = 1, width: int = 2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(width)
        audio.setframerate(rate)
        audio.writeframes(b"\x00" * int(seconds * rate) * channels * width)
    return buffer.getvalue()


class Api:
    """A thin helper over the test client."""

    def __init__(self, client: TestClient, data_dir):
        self.client = client
        self.data_dir = data_dir
        self.id: str | None = None

    @property
    def container(self):
        return self.client.app.state.container

    def create(self, service: str = "ration_card", language: str = "en") -> dict:
        response = self.client.post(
            "/application/create", json={"service_id": service, "language": language, "consent": True}
        )
        assert response.status_code == 200, response.text
        self.id = response.json()["id"]
        return response.json()

    def get(self) -> dict:
        return self.client.get(f"/application/{self.id}").json()

    def say(self, text: str, channel: str = "voice") -> dict:
        response = self.client.post(
            "/ai/next-question", json={"application_id": self.id, "text": text, "channel": channel}
        )
        assert response.status_code == 200, response.text
        return response.json()

    def patch(self, **fields) -> dict:
        response = self.client.patch(f"/application/{self.id}/fields", json={"fields": fields})
        assert response.status_code == 200, response.text
        return response.json()

    def sample(self, sample_id: str) -> dict:
        response = self.client.post("/documents/sample", json={"application_id": self.id, "sample_id": sample_id})
        assert response.status_code == 200, response.text
        return response.json()

    def upload(self, document_type: str, name: str, content: bytes):
        return self.client.post(
            "/documents/upload",
            data={"application_id": self.id, "document_type": document_type},
            files={"file": (name, content, "application/octet-stream")},
        )

    def extract(self, document_id: str) -> dict:
        response = self.client.post("/documents/extract", json={"application_id": self.id, "document_id": document_id})
        assert response.status_code == 200, response.text
        return response.json()

    def delete(self, document_id: str) -> dict:
        response = self.client.delete(f"/documents/{document_id}", params={"application_id": self.id})
        assert response.status_code == 200, response.text
        return response.json()


RATION_VALUES = {
    "full_name": "Aryan Sharma",
    "date_of_birth": "1998-08-15",
    "address": "Pune",
    "pincode": "411001",
    "mobile": "9876543210",
    "annual_family_income": "240000",
    "family_members_count": "3",
    "family_member_names": "Aryan, Sita, Ram",
}


@pytest.fixture
def make_api(tmp_path):
    def build(settings: Settings | None = None, **replacements) -> Api:
        settings = settings or Settings(data_dir=tmp_path / "data")
        client = TestClient(create_app(settings, **replacements), base_url="http://127.0.0.1:8000")
        return Api(client, settings.data_dir)

    return build


@pytest.fixture
def api(make_api) -> Api:
    return make_api()


@pytest.fixture
def ready(api) -> Api:
    """A ration card application with every field and both documents: stage review."""
    api.create()
    api.patch(**RATION_VALUES)
    api.sample("residence_matching")
    api.sample("photograph_sample")
    assert api.get()["stage"] == "review"
    return api
