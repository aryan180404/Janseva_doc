"""Speech: the local speech service (speech/) first, Groq Whisper as the speech-to-text fallback.

Audio and transcripts are never stored or logged. Audio cannot be redacted before it is sent on.
"""
from __future__ import annotations

import io
import logging
import threading
import time
import wave
from collections import OrderedDict
from urllib.parse import quote

import httpx
from fastapi import HTTPException

from . import aadhaar
from .config import Settings
from .http import Client

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3"
ELEVEN_URL = "https://api.elevenlabs.io/v1"
SAMPLE_RATE = 16_000
MAX_SECONDS = 30
MAX_AUDIO_BYTES = SAMPLE_RATE * 2 * MAX_SECONDS + 64 * 1024
MAX_SPEECH_TEXT = 2000
LOCAL_STT_TIMEOUT = httpx.Timeout(60.0, connect=1.5)  # CPU transcription takes several seconds
# CPU synthesis can take minutes: give up early so the browser's own voice takes over.
LOCAL_TTS_TIMEOUT = httpx.Timeout(10.0, connect=1.5)
# After a refused connection, leave the speech service alone this long instead of waiting on it every turn.
LOCAL_RETRY_SECONDS = 120
# ElevenLabs refuses a call when too many run at once. One short wait is better than losing the voice.
ELEVEN_RETRY_STATUS = (429, 500, 502, 503, 504)
ELEVEN_RETRY_SECONDS = 0.4
log = logging.getLogger("janseva.voice")


def check_wav(content: bytes) -> None:
    """Only 16 kHz mono 16-bit PCM WAV of at most 30 seconds."""
    if len(content) > MAX_AUDIO_BYTES:
        raise HTTPException(413, f"Audio must be {MAX_SECONDS} seconds or shorter")
    try:
        with wave.open(io.BytesIO(content)) as audio:
            channels, width, rate = audio.getnchannels(), audio.getsampwidth(), audio.getframerate()
            frames = len(audio.readframes(audio.getnframes())) // max(channels * width, 1)
    except (wave.Error, EOFError, ValueError):
        raise HTTPException(400, "Audio must be a WAV file") from None
    if (channels, width, rate) != (1, 2, SAMPLE_RATE):
        raise HTTPException(400, "Audio must be 16 kHz mono 16-bit WAV")
    if not frames:
        raise HTTPException(400, "The audio is empty")
    if frames > SAMPLE_RATE * MAX_SECONDS + SAMPLE_RATE // 2:  # half a second of buffer rounding
        raise HTTPException(413, f"Audio must be {MAX_SECONDS} seconds or shorter")


def _language(language: str, key: str = "language") -> dict:
    """"auto" lets the engine detect it, for the spoken language menu."""
    return {} if language == "auto" else {key: language}


class Voice:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self._url = settings.speech_url
        self._groq_key = settings.groq_api_key
        self._eleven_key = settings.elevenlabs_api_key
        self._eleven_voice = settings.elevenlabs_voice_id
        self._eleven_tts_model = settings.elevenlabs_tts_model
        self._eleven_stt_model = settings.elevenlabs_stt_model
        self._client = client or httpx.Client(trust_env=False)
        # Groq must stay reachable through any configured proxy; the local service must not use it.
        self._remote = client or Client(repeat_posts=True)
        self._down_until = 0.0
        # Questions repeat on every call, so their audio is kept in memory.
        self._spoken: OrderedDict[str, bytes] = OrderedDict()
        self._spoken_lock = threading.Lock()

    def _local_down(self) -> bool:
        return time.monotonic() < self._down_until

    def _note_failure(self, error: Exception) -> None:
        if isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout)):
            self._down_until = time.monotonic() + LOCAL_RETRY_SECONDS

    def _health(self) -> dict:
        if self._local_down():
            return {}
        try:
            response = self._client.get(f"{self._url}/health", timeout=1.5)
            data = response.json() if response.status_code == 200 else {}
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
            self._note_failure(error)
            return {}
        return data if isinstance(data, dict) else {}

    def status(self) -> dict:
        health = self._health()

        def ready(name: str) -> bool:
            part = health.get(name)
            return isinstance(part, dict) and part.get("ready") is True

        stt = "vaani" if ready("stt") else ("groq-whisper" if self._groq_key else None)
        tts = "indicf5" if ready("tts") else None
        if self._eleven_key:
            stt = "elevenlabs"
            if self._eleven_voice:
                tts = "elevenlabs"
        # Which model is in use, so a hosted copy can be checked without opening its settings.
        stt_model = {"elevenlabs": self._eleven_stt_model, "groq-whisper": GROQ_MODEL}.get(stt)
        tts_model = self._eleven_tts_model if tts == "elevenlabs" else None
        return {"stt": {"engine": stt, "model": stt_model}, "tts": {"engine": tts, "model": tts_model}}

    def transcribe(self, content: bytes, language: str) -> dict:
        check_wav(content)
        # The service reports ready if any one language works, so a refusal for this
        # request (503) falls through to Groq.
        text, engine = self._eleven_stt(content, language), "elevenlabs"
        if text is None:
            text, engine = (None if language == "auto" else self._local_stt(content, language)), "vaani"
        if text is None:
            text, engine = self._groq_stt(content, language), "groq-whisper"
        if text is None:
            raise HTTPException(503, "No speech-to-text engine is available")
        return {"text": aadhaar.redact(text.strip()), "engine": engine}

    def _local_stt(self, content: bytes, language: str) -> str | None:
        if self._local_down():
            return None
        try:
            response = self._client.post(
                f"{self._url}/stt",
                files={"audio": ("audio.wav", content, "audio/wav")},
                data={"language": language},
                timeout=LOCAL_STT_TIMEOUT,
            )
            if response.status_code != 200:
                return None
            text = response.json()["text"]
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError) as error:
            self._note_failure(error)
            return None
        return text if isinstance(text, str) else None

    def _groq_stt(self, content: bytes, language: str) -> str | None:
        if not self._groq_key:
            return None
        try:
            response = self._remote.post(
                GROQ_URL,
                headers={"Authorization": f"Bearer {self._groq_key}"},
                files={"file": ("audio.wav", content, "audio/wav")},
                data={"model": GROQ_MODEL, "response_format": "json", "temperature": "0", **_language(language)},
                timeout=30.0,
            )
            if response.status_code != 200:
                log.warning("Groq transcription failed: HTTP %s", response.status_code)
                return None
            text = response.json()["text"]
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError) as error:
            log.warning("Groq transcription failed: %s", type(error).__name__)
            return None
        return text if isinstance(text, str) else None

    def _eleven(self, path: str, **request) -> httpx.Response:
        url, headers = f"{ELEVEN_URL}/{path}", {"xi-api-key": self._eleven_key}
        response = self._remote.post(url, headers=headers, **request)
        if response.status_code in ELEVEN_RETRY_STATUS:
            time.sleep(ELEVEN_RETRY_SECONDS)
            response = self._remote.post(url, headers=headers, **request)
        return response

    def _eleven_stt(self, content: bytes, language: str) -> str | None:
        if not self._eleven_key:
            return None
        try:
            response = self._eleven(
                "speech-to-text",
                files={"file": ("audio.wav", content, "audio/wav")},
                # Audio-event tags such as "(noise)" must not reach the form.
                data={"model_id": self._eleven_stt_model, "tag_audio_events": "false", **_language(language, "language_code")},
                timeout=30.0,
            )
            if response.status_code != 200:
                log.warning("ElevenLabs transcription failed: HTTP %s", response.status_code)
                return None
            text = response.json()["text"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            log.warning("ElevenLabs transcription failed: %s", type(error).__name__)
            return None
        return text if isinstance(text, str) else None

    def warm(self, texts: list[str]) -> None:
        """Prepare sentences that are about to be spoken. Failures are left to the real request."""
        for text in texts:
            self._eleven_tts(" ".join(text.split()))

    def _eleven_tts(self, text: str) -> bytes | None:
        if not (self._eleven_key and self._eleven_voice):
            return None
        with self._spoken_lock:
            if text in self._spoken:
                self._spoken.move_to_end(text)
                return self._spoken[text]
        try:
            response = self._eleven(
                f"text-to-speech/{quote(self._eleven_voice, safe='')}",
                params={"output_format": "mp3_44100_64"},
                json={"text": text, "model_id": self._eleven_tts_model},
                timeout=20.0,
            )
        except httpx.HTTPError as error:
            log.warning("ElevenLabs speech failed: %s", type(error).__name__)
            return None
        if response.status_code != 200 or not response.content:
            log.warning("ElevenLabs speech failed: HTTP %s", response.status_code)
            return None
        with self._spoken_lock:
            self._spoken[text] = response.content
            while len(self._spoken) > 150:
                self._spoken.popitem(last=False)
        return response.content

    def speak(self, text: str, language: str) -> bytes:
        text = aadhaar.redact(" ".join(text.split()))
        if not text:
            raise HTTPException(400, "text is required")
        if len(text) > MAX_SPEECH_TEXT:
            raise HTTPException(400, f"text is longer than {MAX_SPEECH_TEXT} characters")
        audio = self._eleven_tts(text)
        if audio is not None:
            return audio
        if self._local_down():
            raise HTTPException(503, "Text-to-speech is not available")
        try:
            response = self._client.post(
                f"{self._url}/tts",
                json={"text": text, "language": language},
                timeout=LOCAL_TTS_TIMEOUT,
            )
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            self._note_failure(error)
            raise HTTPException(503, "Text-to-speech is not available") from None
        if response.status_code != 200 or not response.content.startswith(b"RIFF"):
            raise HTTPException(503, "Text-to-speech is not available")
        return response.content
