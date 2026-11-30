"""Download speech models. Nothing runs this automatically.

Get the owner's approval first: it fetches gigabytes, and the gated repositories need terms
accepted on Hugging Face plus `hf auth login`. Without --yes it only prints the plan.

    python scripts/download_models.py                     # plan only
    python scripts/download_models.py --yes               # default set
    python scripts/download_models.py --only whisper-small-vaani-hindi --yes
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.availability import repo_dir  # noqa: E402
from app.config import Settings  # noqa: E402
from app.registry import MODELS, VOICE_FILES, ModelSpec, VoiceFile  # noqa: E402

DEFAULT_ITEMS = ("sravaani-1.0", "indicf5", "vocos", "voices")


def total_bytes(items: list[str]) -> int:
    total = 0
    for item in items:
        if item == "voices":
            total += sum(voice.size_bytes for voice in VOICE_FILES)
        else:
            total += MODELS[item].size_bytes
    return total


def print_plan(items: list[str], settings: Settings) -> None:
    print(f"Model cache: {settings.hub_dir}")
    for item in items:
        if item == "voices":
            size = sum(voice.size_bytes for voice in VOICE_FILES)
            print(f"  voices: {len(VOICE_FILES)} reference clips from GitHub, {size:,} bytes")
            continue
        spec = MODELS[item]
        access = "GATED: accept terms and log in" if spec.gated else "open"
        print(
            f"  {spec.repo_id} @ {spec.revision[:12]}, {spec.size_bytes:,} bytes, "
            f"{spec.licence}, {access}"
        )
        if spec.gated:
            print(f"      https://huggingface.co/{spec.repo_id}")
    print(f"Total: {total_bytes(items):,} bytes ({total_bytes(items) / 1e9:.2f} GB)")


def download_model(spec: ModelSpec, hub_dir: Path, snapshot_download: Callable) -> None:
    snapshot_download(
        repo_id=spec.repo_id,
        revision=spec.revision,
        allow_patterns=list(spec.files),
        cache_dir=str(hub_dir),
    )
    # Downloading by commit does not create refs/main, which offline loading relies on.
    ref = repo_dir(spec, hub_dir) / "refs" / "main"
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text(spec.revision, encoding="utf-8", newline="")


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def download_voice(voice: VoiceFile, folder: Path, fetch: Callable[[str], bytes] = _fetch) -> None:
    data = fetch(voice.url)
    if git_blob_sha1(data) != voice.git_blob_sha1:
        raise RuntimeError(f"{voice.name}: checksum mismatch, not saved")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / voice.name).write_bytes(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download speech models.")
    parser.add_argument(
        "--only", nargs="+", choices=[*MODELS, "voices"], help="download just these"
    )
    parser.add_argument("--yes", action="store_true", help="actually download")
    args = parser.parse_args(argv)
    items = args.only or list(DEFAULT_ITEMS)
    settings = Settings.from_env()

    print_plan(items, settings)
    if not args.yes:
        print("Plan only, nothing downloaded. Add --yes after the owner has approved.")
        return 0

    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import GatedRepoError

    for item in items:
        print(f"Downloading {item} ...")
        if item == "voices":
            for voice in VOICE_FILES:
                download_voice(voice, settings.voices_file.parent / "voices")
            continue
        try:
            download_model(MODELS[item], settings.hub_dir, snapshot_download)
        except GatedRepoError:
            print(
                f"Access refused. Accept the terms at "
                f"https://huggingface.co/{MODELS[item].repo_id} and run `hf auth login`."
            )
            return 1
    print("Done. Review the downloaded .py files before starting the service (see README).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
