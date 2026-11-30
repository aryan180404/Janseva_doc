"""Text-to-speech with IndicF5 (Hindi and Marathi), loaded on first use.

IndicF5 clones a reference clip, so each language needs an audio file and its exact
transcript (voices.json).
"""
from __future__ import annotations

import contextlib
import io
import json
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .availability import find_problem
from .config import DISABLED, Settings, prepare_model_environment
from .errors import Unavailable, log_inference_failure
from .registry import MODELS, ModelSpec
from .text import spell_digits

log = logging.getLogger("speech.tts")

SAMPLE_RATE = 24_000  # IndicF5 output rate
TTS_LANGUAGES = MODELS["indicf5"].languages


@dataclass(frozen=True)
class Voice:
    audio: Path
    text: str


def load_voice(voices_file: Path, language: str) -> Voice:
    """Raises Unavailable with the reason. File paths are relative to voices.json."""
    try:
        entry = json.loads(voices_file.read_text(encoding="utf-8"))[language]
        audio = voices_file.parent / entry["file"]
        text = entry["text"].strip()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise Unavailable(
            f"No valid '{language}' voice in {voices_file.name} ({type(exc).__name__})."
        ) from exc
    if not text:
        # An empty transcript would make IndicF5's code fetch a Whisper model to guess one.
        raise Unavailable(f"The '{language}' voice has no transcript.")
    if not audio.is_file():
        raise Unavailable(
            f"Reference audio {entry['file']} for '{language}' is not downloaded."
        )
    return Voice(audio, text)


def to_pcm16(audio: Any) -> bytes:
    import numpy as np

    samples = np.asarray(audio).reshape(-1)
    if samples.size == 0:
        raise ValueError("the model returned no audio")
    if np.issubdtype(samples.dtype, np.floating):
        samples = np.clip(np.nan_to_num(samples), -1.0, 1.0) * 32767
    elif samples.dtype != np.int16:
        raise TypeError(f"unexpected audio dtype {samples.dtype}")
    return samples.astype("<i2").tobytes()


class IndicF5Runner:
    def __init__(self, model: Any):
        self.model = model

    def synthesize(self, text: str, voice: Voice) -> bytes:
        # IndicF5's code prints the text it is speaking. That is citizen content.
        with contextlib.redirect_stdout(io.StringIO()):
            audio = self.model(text, ref_audio_path=str(voice.audio), ref_text=voice.text)
        return to_pcm16(audio)


def load_indicf5(spec: ModelSpec, settings: Settings) -> IndicF5Runner:
    prepare_model_environment(settings)
    import torch
    from transformers import AutoModel

    # The model code calls torch.compile, which needs a C++ compiler on Windows.
    # This lets it fall back to normal execution without renaming any weights.
    with contextlib.suppress(Exception):
        import torch._dynamo

        torch._dynamo.config.suppress_errors = True

    # As in AI4Bharat's own demo space.
    model = AutoModel.from_pretrained(
        spec.repo_id,
        revision=spec.revision,
        trust_remote_code=True,
        local_files_only=True,
    )
    model = model.to("cuda" if torch.cuda.is_available() else "cpu")
    return IndicF5Runner(model)


class TextToSpeech:
    def __init__(
        self,
        settings: Settings,
        loader: Callable[[ModelSpec, Settings], Any] = load_indicf5,
        find_problem: Callable[[ModelSpec, Path], str | None] = find_problem,
    ):
        self.settings = settings
        self._loader = loader
        self._find_problem = find_problem
        self._runner: Any = None
        self._load_error: str | None = None
        self._lock = threading.Lock()  # one synthesis at a time

    def _model_problem(self) -> str | None:
        if self.settings.tts_model == DISABLED:
            return "Text-to-speech is disabled by configuration."
        if self._load_error:
            return self._load_error
        if self._runner is not None:
            return None
        problems = [
            self._find_problem(MODELS[key], self.settings.hub_dir)
            for key in ("indicf5", "vocos")
        ]
        return " ".join(p for p in problems if p) or None

    def status(self) -> dict[str, Any]:
        model = None
        if self.settings.tts_model != DISABLED:
            model = MODELS["indicf5"].repo_id
        problem = self._model_problem()
        if problem:
            return {"ready": False, "model": model, "detail": problem}

        missing = []
        for language in TTS_LANGUAGES:
            try:
                load_voice(self.settings.voices_file, language)
            except Unavailable as exc:
                missing.append(str(exc))
        return {
            "ready": len(missing) < len(TTS_LANGUAGES),
            "model": model,
            "detail": " ".join(missing) or None,
        }

    def synthesize(self, text: str, language: str) -> tuple[bytes, int]:
        if language not in TTS_LANGUAGES:
            raise Unavailable("IndicF5 has no English voice; it covers Hindi and Marathi here.")
        problem = self._model_problem()
        if problem:
            raise Unavailable(problem)
        voice = load_voice(self.settings.voices_file, language)
        spoken = spell_digits(text, language)
        with self._lock:
            runner = self._load()
            try:
                return runner.synthesize(spoken, voice), SAMPLE_RATE
            except Exception as exc:
                log_inference_failure(log, "synthesis", exc)
                raise Unavailable(f"Synthesis failed ({type(exc).__name__}).") from exc

    def _load(self) -> Any:
        if self._load_error:  # failed while this request waited for the lock
            raise Unavailable(self._load_error)
        if self._runner is None:
            spec = MODELS["indicf5"]
            try:
                self._runner = self._loader(spec, self.settings)
            except Exception as exc:
                log.exception("loading %s failed", spec.repo_id)
                self._load_error = (
                    f"Model {spec.repo_id} failed to load ({type(exc).__name__}: {exc}). "
                    "Restart the service after fixing it."
                )
                raise Unavailable(self._load_error) from exc
        return self._runner
