"""The models this service knows about, pinned to exact revisions. Standard library only.

Revisions, file names and sizes were read from the Hugging Face and GitHub APIs on 2026-11-30.
Several repositories run their own Python code when loaded, so changing a revision means
reviewing that code again.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    key: str
    repo_id: str
    revision: str
    kind: str  # "sravaani" | "whisper" | "indicf5" | "vocos"
    languages: tuple[str, ...]
    files: tuple[str, ...]  # downloaded, and required before the model is reported ready
    size_bytes: int  # total of `files`
    licence: str
    gated: bool  # the owner must accept terms on Hugging Face and log in
    returns_hypotheses: bool = False  # SraVaani-1.0 transcribe(..., return_hypotheses=True)


def _whisper(
    size_name: str, revision: str, weights: tuple[str, ...], total: int
) -> ModelSpec:
    key = f"whisper-{size_name}-vaani-hindi"
    return ModelSpec(
        key=key,
        repo_id=f"ARTPARK-IISc/{key}",
        revision=revision,
        kind="whisper",
        languages=("hi",),
        files=(
            "added_tokens.json",
            "config.json",
            "generation_config.json",
            "merges.txt",
            "normalizer.json",
            "preprocessor_config.json",
            "special_tokens_map.json",
            "tokenizer_config.json",
            "vocab.json",
            *weights,
        ),
        size_bytes=total,
        licence="apache-2.0",
        gated=False,
    )


MODELS: dict[str, ModelSpec] = {
    spec.key: spec
    for spec in (
        ModelSpec(
            key="sravaani-1.0",
            repo_id="ARTPARK-IISc/SraVaani-1.0",
            revision="a7254684e699e464fb70d10ad301e28fa0330cad",
            kind="sravaani",
            languages=("en", "hi", "mr"),
            files=(
                "config.json",
                "configuration_sravaani.py",
                "modeling_sravaani.py",
                "processing_sravaani.py",
                "model-asr.fp16.ts",
                "model_meta.json",
                "preproc.pt",
                "tokenizer.model",
            ),
            size_bytes=909_329_258,
            licence="mit",
            gated=True,
            returns_hypotheses=True,
        ),
        ModelSpec(
            key="sravaani-0.5-live",
            repo_id="ARTPARK-IISc/SraVaani-0.5-live",
            revision="29a15303a55673367134eee9e1d18cb1a2dcaabf",
            kind="sravaani",
            languages=("en", "hi", "mr"),
            files=(
                "config.json",
                "configuration_sravaani_streaming.py",
                "modeling_sravaani_streaming.py",
                "model-asr-streaming.fp16.ts",
                "preproc.pt",
                "tokenizer.model",
            ),
            size_bytes=898_629_489,
            licence="mit",
            gated=True,
        ),
        _whisper(
            "small",
            "180a5e6775eab19b9c195d44f5486e0c1c73d0ac",
            ("model.safetensors",),
            968_903_312,
        ),
        _whisper(
            "medium",
            "8e4d906e0eec66f27a31286e1a034702ef6d11bc",
            ("model.safetensors",),
            3_057_452_465,
        ),
        _whisper(
            "large-v3",
            "63b5cc7c542373350b6be1d8f8823291dce54b26",
            (
                "model.safetensors.index.json",
                "model-00001-of-00002.safetensors",
                "model-00002-of-00002.safetensors",
            ),
            6_176_131_976,
        ),
        ModelSpec(
            key="indicf5",
            repo_id="ai4bharat/IndicF5",
            revision="fb652a96e508091045890dae5bb99fe511facbcf",
            kind="indicf5",
            languages=("hi", "mr"),  # of this app's languages; IndicF5 has no English
            files=("config.json", "model.py", "model.safetensors", "checkpoints/vocab.txt"),
            size_bytes=1_402_806_815,
            licence="mit",
            gated=True,
        ),
        ModelSpec(
            key="vocos",  # vocoder that IndicF5 loads
            repo_id="charactr/vocos-mel-24khz",
            revision="0feb3fdd929bcd6649e0e7c5a688cf7dd012ef21",
            kind="vocos",
            languages=(),
            files=("config.yaml", "pytorch_model.bin"),
            size_bytes=54_366_452,
            licence="mit",
            gated=False,
        ),
    )
}

STT_KINDS = ("sravaani", "whisper")


@dataclass(frozen=True)
class VoiceFile:
    """A reference clip shipped in the IndicF5 GitHub repository."""

    name: str
    size_bytes: int
    git_blob_sha1: str

    @property
    def url(self) -> str:
        return (
            "https://raw.githubusercontent.com/AI4Bharat/IndicF5/"
            f"{INDICF5_CODE_COMMIT}/prompts/{self.name}"
        )


INDICF5_CODE_COMMIT = "13f7c4d627cc10111aea8fe9c0039462cacacdc7"

VOICE_FILES: tuple[VoiceFile, ...] = (
    VoiceFile("PAN_F_HAPPY_00001.wav", 777_644, "925025ac81d781d8ca04d807e73d4768d5a506f2"),
    VoiceFile("MAR_F_WIKI_00001.wav", 574_604, "8ab923480663d628df5c332227a1eaaa5c173104"),
)
