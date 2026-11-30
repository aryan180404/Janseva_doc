"""Stand-ins for the model classes. Nothing here needs torch or any weights."""
import io
import json
import wave
from pathlib import Path

import numpy as np

from app.availability import repo_dir, snapshot_dir
from app.config import Settings
from app.stt import SraVaaniRunner
from app.tts import IndicF5Runner


def make_wav(seconds=1.0, rate=16_000, channels=1, width=2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(width)
        writer.setframerate(rate)
        writer.writeframes(b"\x01" * (int(seconds * rate) * channels * width))
    return buffer.getvalue()


class Hypothesis:
    def __init__(self, text):
        self.text = text


class FakeSraVaani:
    """Mimics SraVaani's transcribe([path], return_hypotheses=True)."""

    def __init__(self, text="नमस्ते", error=None):
        self.text = text
        self.error = error
        self.calls = []

    def transcribe(self, paths, **kwargs):
        with wave.open(paths[0], "rb") as reader:
            shape = (reader.getframerate(), reader.getnchannels(), reader.getsampwidth())
        self.calls.append({"paths": paths, "kwargs": kwargs, "wav": shape})
        if self.error:
            raise self.error
        return [Hypothesis(f"  {self.text} ")]


class FakeIndicF5:
    """Mimics model(text, ref_audio_path=..., ref_text=...), including its printing."""

    def __init__(self, error=None, audio=None):
        self.error = error
        self.audio = np.array([0, 1000, -1000], dtype=np.int16) if audio is None else audio
        self.calls = []

    def __call__(self, text, ref_audio_path, ref_text):
        print("gen_text 0", text)
        self.calls.append({"text": text, "ref_audio_path": ref_audio_path, "ref_text": ref_text})
        if self.error:
            raise self.error
        return self.audio


class CountingLoader:
    def __init__(self, runner=None, error=None):
        self.runner = runner
        self.error = error
        self.loaded = []

    def __call__(self, spec, settings):
        self.loaded.append(spec.key)
        if self.error:
            raise self.error
        return self.runner


def sravaani_loader(model=None, error=None):
    return CountingLoader(SraVaaniRunner(model or FakeSraVaani(), True), error)


def indicf5_loader(model=None, error=None):
    return CountingLoader(IndicF5Runner(model or FakeIndicF5()), error)


def nothing_missing(spec, hub_dir):
    return None


def make_voices(folder: Path, languages=("hi", "mr")) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    entries = {}
    for language in languages:
        (folder / f"{language}.wav").write_bytes(make_wav())
        entries[language] = {"file": f"{language}.wav", "text": f"reference {language}"}
    path = folder / "voices.json"
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def fake_download(spec, hub_dir: Path) -> None:
    """Lay out empty files the way a Hugging Face cache would."""
    for name in spec.files:
        path = snapshot_dir(spec, hub_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
    ref = repo_dir(spec, hub_dir) / "refs" / "main"
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text(spec.revision, encoding="utf-8")


def settings_for(tmp_path: Path, **changes) -> Settings:
    changes.setdefault("hub_dir", tmp_path / "hub")
    changes.setdefault("voices_file", make_voices(tmp_path / "voices"))
    return Settings(**changes)
