"""The adapters around the real libraries, with fake torch/transformers modules."""
import os
import sys
import types

import numpy as np
import pytest

from app import availability
from app.audio import Wav
from app.config import Settings, prepare_model_environment
from app.errors import Unavailable
from app.registry import MODELS
from app.stt import SraVaaniRunner, WhisperRunner, load_sravaani, load_whisper
from app.text import spell_digits
from app.tts import IndicF5Runner, Voice, load_indicf5, load_voice, to_pcm16
from fakes import FakeIndicF5, FakeSraVaani, fake_download, make_voices

WAV = Wav(np.array([0, 16384, -32768], dtype="<i2").tobytes(), 16_000)


@pytest.fixture(autouse=True)
def keep_environment(monkeypatch):
    monkeypatch.setattr(os, "environ", dict(os.environ))


def test_sravaani_gets_a_temporary_wav_that_is_deleted():
    model = FakeSraVaani("काही मजकूर")
    assert SraVaaniRunner(model, True).transcribe(WAV).strip() == "काही मजकूर"
    call = model.calls[0]
    assert call["kwargs"] == {"return_hypotheses": True}
    assert call["wav"] == (16_000, 1, 2)
    assert not os.path.exists(call["paths"][0])


def test_sravaani_live_returns_plain_strings():
    class Live:
        def transcribe(self, paths):
            return ["text"]

    assert SraVaaniRunner(Live(), False).transcribe(WAV) == "text"


def test_whisper_gets_float_samples():
    seen = {}

    def pipe(inputs):
        seen.update(inputs)
        return {"text": "ठीक"}

    assert WhisperRunner(pipe).transcribe(WAV) == "ठीक"
    assert seen["sampling_rate"] == 16_000
    assert seen["raw"].dtype == np.float32
    assert seen["raw"].tolist() == [0.0, 0.5, -1.0]


def test_indicf5_hides_what_the_model_prints(capsys):
    model = FakeIndicF5()
    voice = Voice(audio=__file__, text="ref")
    IndicF5Runner(model).synthesize("नाम", voice)
    assert capsys.readouterr().out == ""
    assert model.calls[0]["ref_text"] == "ref"


def test_pcm_conversion():
    as_int = np.array([1, -1], dtype=np.int16)
    assert to_pcm16(as_int) == as_int.tobytes()
    floats = np.array([0.0, 1.0, -2.0, np.nan], dtype=np.float32)
    assert np.frombuffer(to_pcm16(floats), "<i2").tolist() == [0, 32767, -32767, 0]
    with pytest.raises(ValueError):
        to_pcm16(np.array([], dtype=np.int16))
    with pytest.raises(TypeError):
        to_pcm16(np.array([1], dtype=np.int32))


@pytest.fixture
def fake_libraries(monkeypatch):
    calls = {}

    class Model:
        def to(self, device):
            calls["device"] = device
            return self

        def eval(self):
            return self

    class AutoModel:
        @staticmethod
        def from_pretrained(repo_id, **kwargs):
            calls["from_pretrained"] = (repo_id, kwargs)
            calls["offline"] = os.environ.get("HF_HUB_OFFLINE")
            return Model()

    class Tokenizer:
        def get_decoder_prompt_ids(self, language, task):
            return [language, task]

    def pipeline(**kwargs):
        calls["pipeline"] = kwargs
        pipe = types.SimpleNamespace(tokenizer=Tokenizer())
        pipe.model = types.SimpleNamespace(config=types.SimpleNamespace())
        calls["pipe"] = pipe
        return pipe

    torch = types.ModuleType("torch")
    torch.cuda = types.SimpleNamespace(is_available=lambda: False)
    transformers = types.ModuleType("transformers")
    transformers.AutoModel = AutoModel
    transformers.pipeline = pipeline
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    return calls


@pytest.mark.parametrize(
    "load, key", [(load_sravaani, "sravaani-1.0"), (load_indicf5, "indicf5")]
)
def test_remote_code_models_load_pinned_and_offline(fake_libraries, load, key):
    spec = MODELS[key]
    load(spec, Settings())
    repo_id, kwargs = fake_libraries["from_pretrained"]
    assert repo_id == spec.repo_id
    assert kwargs == {
        "revision": spec.revision,
        "trust_remote_code": True,
        "local_files_only": True,
    }
    assert fake_libraries["offline"] == "1"
    assert fake_libraries["device"] == "cpu"


def test_whisper_loads_from_the_local_snapshot(fake_libraries, tmp_path):
    spec = MODELS["whisper-small-vaani-hindi"]
    load_whisper(spec, Settings(hub_dir=tmp_path))
    assert fake_libraries["pipeline"]["model"] == str(availability.snapshot_dir(spec, tmp_path))
    assert fake_libraries["pipe"].model.config.forced_decoder_ids == ["hi", "transcribe"]


def test_model_environment_is_offline_and_local(tmp_path):
    prepare_model_environment(Settings(hub_dir=tmp_path))
    assert os.environ["HF_HUB_CACHE"] == str(tmp_path)
    assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert os.environ["TRANSFORMERS_OFFLINE"] == "1"


def test_availability_checks_packages_files_and_ref(tmp_path, monkeypatch):
    spec = MODELS["sravaani-1.0"]
    monkeypatch.setattr(availability, "missing_modules", lambda spec: [])
    assert "not downloaded" in availability.find_problem(spec, tmp_path)

    fake_download(spec, tmp_path)
    assert availability.find_problem(spec, tmp_path) is None

    (availability.repo_dir(spec, tmp_path) / "refs" / "main").write_text("other")
    assert "refs/main" in availability.find_problem(spec, tmp_path)

    (availability.snapshot_dir(spec, tmp_path) / "model-asr.fp16.ts").unlink()
    assert "1 of 8 files missing" in availability.find_problem(spec, tmp_path)

    monkeypatch.setattr(availability, "missing_modules", lambda spec: ["torch"])
    assert "Missing Python packages: torch" in availability.find_problem(spec, tmp_path)


@pytest.mark.parametrize("version, rejected", [("0.1.0", False), ("1.1.21", True)])
def test_the_pypi_f5_tts_package_is_rejected(tmp_path, monkeypatch, version, rejected):
    spec = MODELS["indicf5"]
    fake_download(spec, tmp_path)
    monkeypatch.setattr(availability, "missing_modules", lambda spec: [])
    monkeypatch.setattr(availability.importlib.metadata, "version", lambda name: version)
    problem = availability.find_problem(spec, tmp_path)
    assert ("PyPI package" in (problem or "")) is rejected


def test_voice_needs_a_transcript_and_audio(tmp_path):
    voices = make_voices(tmp_path, ("hi",))
    assert load_voice(voices, "hi").text == "reference hi"
    (tmp_path / "hi.wav").unlink()
    with pytest.raises(Unavailable, match="not downloaded"):
        load_voice(voices, "hi")
    voices.write_text('{"hi": {"file": "x.wav", "text": " "}}', encoding="utf-8")
    with pytest.raises(Unavailable, match="no transcript"):
        load_voice(voices, "hi")
    voices.write_text("[]", encoding="utf-8")
    with pytest.raises(Unavailable, match="No valid"):
        load_voice(voices, "hi")


@pytest.mark.parametrize(
    "text, language, expected",
    [
        ("आय 2,40,000 रुपये।", "hi", "आय दो चार शून्य शून्य शून्य शून्य रुपये।"),
        ("पिन 411001?", "mr", "पिन चार एक एक शून्य शून्य एक?"),
        ("15-08", "mr", "एक पाच, शून्य आठ"),
        ("५ सदस्य", "mr", "पाच सदस्य"),
        ("कोई अंक नहीं, ठीक है।", "hi", "कोई अंक नहीं, ठीक है।"),
    ],
)
def test_digits_are_spelled_out(text, language, expected):
    assert spell_digits(text, language) == expected


def test_settings_from_environment():
    settings = Settings.from_env(
        {"SPEECH_STT_MODEL_HI": "whisper-medium-vaani-hindi", "SPEECH_TTS_MODEL": "none"}
    )
    assert settings.stt_models == {
        "en": "sravaani-1.0",
        "hi": "whisper-medium-vaani-hindi",
        "mr": "sravaani-1.0",
    }
    assert settings.tts_model == "none"
    assert settings.hub_dir == Settings().hub_dir


@pytest.mark.parametrize(
    "env",
    [
        {"SPEECH_STT_MODEL_MR": "whisper-small-vaani-hindi"},
        {"SPEECH_STT_MODEL_HI": "indicf5"},
        {"SPEECH_STT_MODEL_EN": "typo"},
        {"SPEECH_TTS_MODEL": "other"},
        {"SPEECH_DEVICE": "gpu"},
    ],
)
def test_bad_settings_fail_at_startup(env):
    with pytest.raises(ValueError):
        Settings.from_env(env)
