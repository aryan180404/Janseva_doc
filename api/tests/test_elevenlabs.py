import httpx

from app.config import Settings
from app.voice import Voice


def voice_with(handler, **settings):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return Voice(Settings(elevenlabs_api_key="k", elevenlabs_voice_id="v1", **settings), client)


def test_elevenlabs_is_used_for_speech_and_transcription():
    seen = []

    def handler(request):
        seen.append((request.url.path, request.headers.get("xi-api-key")))
        if "text-to-speech" in request.url.path:
            return httpx.Response(200, content=b"ID3mp3")
        return httpx.Response(200, json={"text": "  Asha Patil "})

    voice = voice_with(handler)

    assert voice.speak("hello", "en") == b"ID3mp3"
    assert voice._eleven_stt(b"RIFF", "en") == "  Asha Patil "
    assert voice.status() == {
        "stt": {"engine": "elevenlabs", "model": "scribe_v3"},
        "tts": {"engine": "elevenlabs", "model": "eleven_v4_turbo"},
    }
    assert ("/v1/text-to-speech/v1", "k") in seen and ("/v1/speech-to-text", "k") in seen


def test_elevenlabs_failure_falls_through():
    voice = voice_with(lambda request: httpx.Response(401))

    assert voice._eleven_stt(b"RIFF", "en") is None
    assert voice._eleven_tts("hello") is None
