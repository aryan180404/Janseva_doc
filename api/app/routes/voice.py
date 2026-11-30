from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from ..container import Container, container
from ..models import Language, SpeakRequest
from ..voice import MAX_AUDIO_BYTES

router = APIRouter()


@router.get("/voice/status")
def status(app: Container = Depends(container)):
    return app.voice.status()


@router.post("/voice/transcribe")
def transcribe(audio: UploadFile = File(...), language: Literal["en", "hi", "mr", "auto"] = Form(...), app: Container = Depends(container)):
    return app.voice.transcribe(audio.file.read(MAX_AUDIO_BYTES + 1), language)


@router.post("/voice/speak")
def speak(body: SpeakRequest, app: Container = Depends(container)):
    audio = app.voice.speak(body.text, body.language)
    # The local service returns WAV, ElevenLabs returns MP3.
    return Response(audio, media_type="audio/wav" if audio.startswith(b"RIFF") else "audio/mpeg")
