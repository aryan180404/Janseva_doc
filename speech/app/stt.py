"""Speech-to-text: one Vaani-trained model per language, loaded on first use."""
from __future__ import annotations

import logging
import tempfile
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from .audio import Wav, encode_wav
from .availability import find_problem, snapshot_dir
from .config import DISABLED, LANGUAGES, Settings, prepare_model_environment
from .errors import Unavailable, log_inference_failure
from .registry import MODELS, ModelSpec

log = logging.getLogger("speech.stt")


class SraVaaniRunner:
    def __init__(self, model: Any, returns_hypotheses: bool):
        self.model = model
        self.returns_hypotheses = returns_hypotheses

    def transcribe(self, wav: Wav) -> str:
        kwargs = {"return_hypotheses": True} if self.returns_hypotheses else {}
        # The model card passes file paths. The recording is deleted straight afterwards.
        with tempfile.TemporaryDirectory(prefix="speech-") as folder:
            path = Path(folder) / "audio.wav"
            path.write_bytes(encode_wav(wav.pcm, wav.sample_rate))
            result = self.model.transcribe([str(path)], **kwargs)
        first = result[0] if isinstance(result, (list, tuple)) else result
        return first if isinstance(first, str) else first.text


class WhisperRunner:
    def __init__(self, pipe: Callable[..., Mapping[str, Any]]):
        self.pipe = pipe

    def transcribe(self, wav: Wav) -> str:
        import numpy as np

        samples = np.frombuffer(wav.pcm, dtype="<i2").astype(np.float32) / 32768.0
        return self.pipe({"raw": samples, "sampling_rate": wav.sample_rate})["text"]


def _device(settings: Settings, torch: Any) -> str:
    if settings.device != "auto":
        return settings.device
    return "cuda" if torch.cuda.is_available() else "cpu"


def load_sravaani(spec: ModelSpec, settings: Settings) -> SraVaaniRunner:
    prepare_model_environment(settings)
    import torch
    from transformers import AutoModel

    model = AutoModel.from_pretrained(
        spec.repo_id,
        revision=spec.revision,
        trust_remote_code=True,
        local_files_only=True,
    )
    model = model.to(_device(settings, torch)).eval()
    return SraVaaniRunner(model, spec.returns_hypotheses)


def load_whisper(spec: ModelSpec, settings: Settings) -> WhisperRunner:
    prepare_model_environment(settings)
    import torch
    from transformers import pipeline

    # As on the model card.
    pipe = pipeline(
        task="automatic-speech-recognition",
        model=str(snapshot_dir(spec, settings.hub_dir)),
        chunk_length_s=30,
        device=_device(settings, torch),
    )
    pipe.model.config.forced_decoder_ids = pipe.tokenizer.get_decoder_prompt_ids(
        language=spec.languages[0], task="transcribe"
    )
    return WhisperRunner(pipe)


LOADERS = {"sravaani": load_sravaani, "whisper": load_whisper}


class SpeechToText:
    def __init__(
        self,
        settings: Settings,
        loaders: Mapping[str, Callable[[ModelSpec, Settings], Any]] = LOADERS,
        find_problem: Callable[[ModelSpec, Path], str | None] = find_problem,
    ):
        self.settings = settings
        self._loaders = loaders
        self._find_problem = find_problem
        self._runners: dict[str, Any] = {}
        self._load_errors: dict[str, str] = {}
        self._lock = threading.Lock()  # one transcription at a time

    def _problem(self, key: str) -> str | None:
        """Never takes the lock, so /health answers while a model is busy."""
        if key == DISABLED:
            return "Speech-to-text is disabled by configuration."
        if key in self._load_errors:
            return self._load_errors[key]
        if key in self._runners:
            return None
        return self._find_problem(MODELS[key], self.settings.hub_dir)

    def status(self) -> dict[str, Any]:
        """`ready` means at least one language can be served, not that it is in memory."""
        chosen = {language: self.settings.stt_models[language] for language in LANGUAGES}
        problems = {}
        for language, key in chosen.items():
            problem = self._problem(key)
            if problem:
                problems[language] = problem

        enabled = {lang: MODELS[k].repo_id for lang, k in chosen.items() if k != DISABLED}
        if not enabled:
            model = None
        elif len(set(enabled.values())) == 1:
            model = next(iter(enabled.values()))
        else:
            model = "; ".join(f"{lang}={repo}" for lang, repo in enabled.items())

        if not problems:
            detail = None
        elif len(problems) == len(LANGUAGES) and len(set(problems.values())) == 1:
            detail = next(iter(problems.values()))
        else:
            detail = " | ".join(f"{lang}: {text}" for lang, text in problems.items())

        return {"ready": len(problems) < len(LANGUAGES), "model": model, "detail": detail}

    def transcribe(self, wav: Wav, language: str) -> str:
        key = self.settings.stt_models[language]
        problem = self._problem(key)
        if problem:
            raise Unavailable(problem)
        with self._lock:
            runner = self._runner(key)
            try:
                return runner.transcribe(wav).strip()
            except Exception as exc:
                log_inference_failure(log, "transcription", exc)
                raise Unavailable(f"Transcription failed ({type(exc).__name__}).") from exc

    def _runner(self, key: str) -> Any:
        if key in self._load_errors:  # failed while this request waited for the lock
            raise Unavailable(self._load_errors[key])
        if key not in self._runners:
            spec = MODELS[key]
            try:
                self._runners[key] = self._loaders[spec.kind](spec, self.settings)
            except Exception as exc:
                log.exception("loading %s failed", spec.repo_id)
                self._load_errors[key] = (
                    f"Model {spec.repo_id} failed to load ({type(exc).__name__}: {exc}). "
                    "Restart the service after fixing it."
                )
                raise Unavailable(self._load_errors[key]) from exc
        return self._runners[key]
