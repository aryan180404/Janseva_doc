"""The download script, with fake fetchers. No network."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import download_models  # noqa: E402

from app import availability  # noqa: E402
from app.registry import MODELS, VoiceFile  # noqa: E402


def test_without_yes_it_only_prints_the_plan(monkeypatch, capsys):
    # Importing huggingface_hub would raise: proof the plan path never reaches it.
    monkeypatch.setitem(sys.modules, "huggingface_hub", None)
    monkeypatch.setattr(download_models, "_fetch", pytest.fail)
    assert download_models.main([]) == 0
    out = capsys.readouterr().out
    assert "nothing downloaded" in out
    assert "GATED" in out
    assert "2,367,854,773 bytes" in out


def test_download_is_pinned_and_writes_the_main_ref(tmp_path):
    spec = MODELS["indicf5"]
    seen = {}

    def snapshot_download(**kwargs):
        seen.update(kwargs)
        for name in kwargs["allow_patterns"]:
            path = availability.snapshot_dir(spec, tmp_path) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"")

    download_models.download_model(spec, tmp_path, snapshot_download)
    assert seen["revision"] == spec.revision
    assert seen["allow_patterns"] == list(spec.files)
    assert seen["cache_dir"] == str(tmp_path)
    assert availability.file_problem(spec, tmp_path) is None


def test_voice_is_saved_only_when_the_checksum_matches(tmp_path):
    data = b"hello\n"
    # `git hash-object` of "hello\n"
    good = VoiceFile("a.wav", len(data), "ce013625030ba8dba906f756967f9e9ca394464a")
    download_models.download_voice(good, tmp_path, fetch=lambda url: data)
    assert (tmp_path / "a.wav").read_bytes() == data

    bad = VoiceFile("b.wav", len(data), "0" * 40)
    with pytest.raises(RuntimeError, match="checksum"):
        download_models.download_voice(bad, tmp_path, fetch=lambda url: data)
    assert not (tmp_path / "b.wav").exists()
