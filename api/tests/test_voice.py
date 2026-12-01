"""Voice endpoints with a mocked speech service and a mocked Groq Whisper."""
import httpx
import pytest

from app.config import Settings
from app.voice import Voice

from .conftest import mock_client, wav_bytes

AUDIO = wav_bytes()


class Speech:
    """Mock of the speech service (contract v0.2 D) and of Groq's transcription endpoint."""

    def __init__(self, stt_ready=True, tts_ready=True, stt=200, tts=200, groq=200, down=False):
        self.stt_ready, self.tts_ready = stt_ready, tts_ready
        self.stt, self.tts, self.groq, self.down = stt, tts, groq, down
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        request.read()
        if request.url.host == "api.groq.com":
            return httpx.Response(self.groq, json={"text": " नमस्ते "})
        if self.down:
            raise httpx.ConnectError("refused", request=request)
        if request.url.path == "/health":
            return httpx.Response(200, json={
                "stt": {"ready": self.stt_ready, "model": "m", "detail": None},
                "tts": {"ready": self.tts_ready, "model": "m", "detail": None},
            })
        if request.url.path == "/stt":
            if isinstance(self.stt, Exception):
                raise self.stt
            return httpx.Response(self.stt, json={"text": "पुणे"})
        if isinstance(self.tts, Exception):
            raise self.tts
        return httpx.Response(self.tts, content=AUDIO if self.tts == 200 else b"{}")


@pytest.fixture
def voice_api(make_api, tmp_path):
    def build(speech: Speech, groq_key: str = "test-key"):
        settings = Settings(data_dir=tmp_path / "data", groq_api_key=groq_key)
        return make_api(settings, voice=Voice(settings, mock_client(speech)))

    return build


def transcribe(api, audio=AUDIO, language="mr"):
    return api.client.post(
        "/voice/transcribe", files={"audio": ("a.wav", audio, "audio/wav")}, data={"language": language}
    )


@pytest.mark.parametrize(
    "speech,key,stt,tts",
    [
        (Speech(), "k", "vaani", "indicf5"),
        (Speech(stt_ready=False, tts_ready=False), "k", "groq-whisper", None),
        (Speech(down=True), "k", "groq-whisper", None),
        (Speech(down=True), "", None, None),
    ],
)
def test_status(voice_api, speech, key, stt, tts):
    api = voice_api(speech, key)
    status = api.client.get("/voice/status").json()
    assert (status["stt"]["engine"], status["tts"]["engine"]) == (stt, tts)
    assert status["stt"]["model"] == ("whisper-large-v3" if stt == "groq-whisper" else None)


def test_transcribe_uses_the_local_service_first(voice_api):
    speech = Speech()
    response = transcribe(voice_api(speech))
    assert response.json() == {"text": "पुणे", "engine": "vaani"}
    request = speech.requests[0]
    assert str(request.url) == "http://127.0.0.1:8100/stt"
    assert b'name="audio"' in request.content and b'name="language"' in request.content
    assert request.extensions["timeout"]["read"] == 60.0


@pytest.mark.parametrize("speech", [Speech(down=True), Speech(stt=503), Speech(stt=httpx.ReadTimeout("slow"))])
def test_transcribe_falls_back_to_groq_whisper(voice_api, speech):
    # "ready" in /health only means some language works: a per-request 503 still falls back.
    response = transcribe(voice_api(speech))
    assert response.json() == {"text": "नमस्ते", "engine": "groq-whisper"}
    request = speech.requests[-1]
    assert str(request.url) == "https://api.groq.com/openai/v1/audio/transcriptions"
    assert request.headers["authorization"] == "Bearer test-key"
    for part in (b'name="file"', b"whisper-large-v3", b'name="language"', b"mr", b'name="response_format"'):
        assert part in request.content


@pytest.mark.parametrize("speech,key", [(Speech(down=True), ""), (Speech(stt=503, groq=500), "k")])
def test_transcribe_503_without_an_engine(voice_api, speech, key):
    response = transcribe(voice_api(speech, key))
    assert response.status_code == 503 and isinstance(response.json()["detail"], str)


@pytest.mark.parametrize(
    "audio,status",
    [
        (b"not audio", 400), (wav_bytes(rate=8000), 400), (wav_bytes(channels=2), 400), (wav_bytes(width=1), 400),
        (wav_bytes(seconds=0), 400), (wav_bytes(seconds=31), 413), (wav_bytes(seconds=45), 413),
    ],
)
def test_transcribe_checks_the_audio(voice_api, audio, status):
    speech = Speech()
    response = transcribe(voice_api(speech), audio)
    assert response.status_code == status and isinstance(response.json()["detail"], str)
    assert speech.requests == []


def test_speak(voice_api):
    speech = Speech()
    response = voice_api(speech).client.post("/voice/speak", json={"text": "नमस्ते", "language": "hi"})
    assert response.headers["content-type"] == "audio/wav" and response.content == AUDIO
    assert speech.requests[0].extensions["timeout"]["read"] == 10.0


@pytest.mark.parametrize(
    "speech", [Speech(down=True), Speech(tts=503), Speech(tts=500), Speech(tts=httpx.ReadTimeout("minutes"))]
)
def test_speak_503_so_the_browser_voice_takes_over(voice_api, speech):
    response = voice_api(speech).client.post("/voice/speak", json={"text": "hello", "language": "en"})
    assert response.status_code == 503 and isinstance(response.json()["detail"], str)


def test_speak_validates_the_request(voice_api):
    client = voice_api(Speech()).client
    assert client.post("/voice/speak", json={"text": "  ", "language": "hi"}).status_code == 400
    assert client.post("/voice/speak", json={"text": "x" * 2001, "language": "hi"}).status_code == 400
    assert client.post("/voice/speak", json={"text": "x", "language": "ta"}).status_code == 422
