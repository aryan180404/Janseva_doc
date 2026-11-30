"""Settings, all from environment variables."""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .registry import MODELS, STT_KINDS

SPEECH_DIR = Path(__file__).resolve().parent.parent
LANGUAGES = ("en", "hi", "mr")
DEFAULT_STT = "sravaani-1.0"
DISABLED = "none"


def _default_stt() -> dict[str, str]:
    return {language: DEFAULT_STT for language in LANGUAGES}


@dataclass(frozen=True)
class Settings:
    hub_dir: Path = SPEECH_DIR / "models" / "hub"
    voices_file: Path = SPEECH_DIR / "voices.json"
    stt_models: Mapping[str, str] = field(default_factory=_default_stt)
    tts_model: str = "indicf5"
    device: str = "auto"  # speech-to-text device: auto | cpu | cuda

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env

        stt_models = {}
        for language in LANGUAGES:
            name = f"SPEECH_STT_MODEL_{language.upper()}"
            key = env.get(name) or DEFAULT_STT
            if key != DISABLED:
                spec = MODELS.get(key)
                if spec is None or spec.kind not in STT_KINDS:
                    valid = [k for k, s in MODELS.items() if s.kind in STT_KINDS]
                    raise ValueError(f"{name} must be one of {valid + [DISABLED]}")
                if language not in spec.languages:
                    raise ValueError(f"{name}: {key} does not cover '{language}'")
            stt_models[language] = key

        tts_model = env.get("SPEECH_TTS_MODEL") or "indicf5"
        if tts_model not in ("indicf5", DISABLED):
            raise ValueError("SPEECH_TTS_MODEL must be 'indicf5' or 'none'")

        device = env.get("SPEECH_DEVICE") or "auto"
        if device not in ("auto", "cpu", "cuda"):
            raise ValueError("SPEECH_DEVICE must be auto, cpu or cuda")

        return cls(
            hub_dir=Path(env.get("SPEECH_HUB_DIR") or cls.hub_dir),
            voices_file=Path(env.get("SPEECH_VOICES_FILE") or cls.voices_file),
            stt_models=stt_models,
            tts_model=tts_model,
            device=device,
        )


def prepare_model_environment(settings: Settings) -> None:
    """Call before importing any model library: they read these at import time.

    The service only ever reads files already on disk. It never downloads.
    """
    os.environ["HF_HUB_CACHE"] = str(settings.hub_dir)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["WANDB_MODE"] = "disabled"  # the IndicF5 package imports wandb
