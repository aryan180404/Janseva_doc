"""Can a model be loaded? Checked without importing any model library."""
from __future__ import annotations

import importlib.metadata
import importlib.util
from pathlib import Path

from .registry import ModelSpec

REQUIRED_MODULES: dict[str, tuple[str, ...]] = {
    "sravaani": ("torch", "transformers", "sentencepiece", "soundfile"),
    "whisper": ("torch", "transformers", "numpy"),
    "indicf5": (
        "torch",
        "torchaudio",
        "transformers",
        "f5_tts",
        "vocos",
        "pydub",
        "soundfile",
        "safetensors",
        "numpy",
    ),
    "vocos": (),
}


def repo_dir(spec: ModelSpec, hub_dir: Path) -> Path:
    """The repository folder inside a Hugging Face cache."""
    return hub_dir / ("models--" + spec.repo_id.replace("/", "--"))


def snapshot_dir(spec: ModelSpec, hub_dir: Path) -> Path:
    return repo_dir(spec, hub_dir) / "snapshots" / spec.revision


def missing_modules(spec: ModelSpec) -> list[str]:
    return [m for m in REQUIRED_MODULES[spec.kind] if importlib.util.find_spec(m) is None]


def _wrong_f5_tts() -> bool:
    """PyPI `f5-tts` 1.x shares the module name but makes IndicF5 speak the wrong words
    without any error (huggingface.co/ai4bharat/IndicF5/discussions/47)."""
    try:
        version = importlib.metadata.version("f5_tts")
    except importlib.metadata.PackageNotFoundError:
        return False
    return version.split(".")[0] != "0"


def file_problem(spec: ModelSpec, hub_dir: Path) -> str | None:
    snapshot = snapshot_dir(spec, hub_dir)
    missing = [name for name in spec.files if not (snapshot / name).is_file()]
    if missing:
        terms = " Accept its terms on Hugging Face and log in first." if spec.gated else ""
        return (
            f"Model {spec.repo_id} is not downloaded ({len(missing)} of {len(spec.files)} "
            f"files missing).{terms} See speech/README.md."
        )
    # Remote model code may ask for files without a revision, which resolves through refs/main.
    ref = repo_dir(spec, hub_dir) / "refs" / "main"
    if not ref.is_file() or ref.read_text(encoding="utf-8").strip() != spec.revision:
        return (
            f"Model {spec.repo_id}: refs/main is not the pinned revision. "
            "Run scripts/download_models.py again."
        )
    return None


def find_problem(spec: ModelSpec, hub_dir: Path) -> str | None:
    """None when the model can be loaded, otherwise what is missing."""
    problems = []
    modules = missing_modules(spec)
    if modules:
        problems.append(
            f"Missing Python packages: {', '.join(modules)} (install requirements-ml.txt)."
        )
    if spec.kind == "indicf5" and "f5_tts" not in modules and _wrong_f5_tts():
        problems.append(
            "The installed f5_tts is the PyPI package, not the IndicF5 one. "
            "Uninstall f5-tts and install requirements-ml.txt."
        )
    files = file_problem(spec, hub_dir)
    if files:
        problems.append(files)
    return " ".join(problems) or None
