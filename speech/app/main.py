"""HTTP contract: docs/API.md, "Amendments v0.2" section D.

GET  /health -> {"stt": {"ready", "model", "detail"}, "tts": {same}}
POST /stt    multipart: audio, language -> {"text"}
POST /tts    {"text", "language"} -> audio/wav
503 when a model is not available. Errors are {"detail": string}.
"""
from __future__ import annotations

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from .audio import MAX_UPLOAD_BYTES, BadAudio, encode_wav, parse_wav
from .config import LANGUAGES, Settings
from .errors import Unavailable
from .stt import SpeechToText
from .tts import TextToSpeech

MAX_TTS_CHARS = 2000


class SpeakRequest(BaseModel):
    text: str
    language: str


def _check_language(language: str) -> None:
    if language not in LANGUAGES:
        raise HTTPException(400, "language must be en, hi or mr")


def create_app(
    settings: Settings | None = None,
    stt: SpeechToText | None = None,
    tts: TextToSpeech | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    stt = stt or SpeechToText(settings)
    tts = tts or TextToSpeech(settings)
    app = FastAPI(title="JanSeva speech service")

    @app.exception_handler(RequestValidationError)
    def invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Name the bad fields only, never echo what was sent.
        fields = sorted({str(error["loc"][-1]) for error in exc.errors()})
        return JSONResponse({"detail": f"invalid request: {', '.join(fields)}"}, 400)

    @app.exception_handler(Unavailable)
    def unavailable(_: Request, exc: Unavailable) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, 503)

    @app.get("/health")
    def health() -> dict:
        return {"stt": stt.status(), "tts": tts.status()}

    # Plain `def` endpoints run in a thread pool, so slow models do not block /health.
    @app.post("/stt")
    def transcribe(audio: UploadFile = File(...), language: str = Form(...)) -> dict:
        _check_language(language)
        data = audio.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "audio file is too large (30 seconds at most)")
        try:
            wav = parse_wav(data)
        except BadAudio as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"text": stt.transcribe(wav, language)}

    @app.post("/tts")
    def speak(request: SpeakRequest) -> Response:
        _check_language(request.language)
        text = request.text.strip()
        if not text:
            raise HTTPException(400, "text is empty")
        if len(text) > MAX_TTS_CHARS:
            raise HTTPException(400, f"text is longer than {MAX_TTS_CHARS} characters")
        pcm, sample_rate = tts.synthesize(text, request.language)
        return Response(encode_wav(pcm, sample_rate), media_type="audio/wav")

    return app
