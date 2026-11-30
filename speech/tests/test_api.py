import io
import wave

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.stt import SpeechToText
from app.tts import TextToSpeech
from fakes import (
    FakeIndicF5,
    FakeSraVaani,
    indicf5_loader,
    make_voices,
    make_wav,
    nothing_missing,
    settings_for,
    sravaani_loader,
)


def client_for(settings, stt_loader=None, tts_loader=None, check=nothing_missing):
    stt_loader = stt_loader or sravaani_loader()
    stt = SpeechToText(
        settings, loaders={"sravaani": stt_loader, "whisper": stt_loader}, find_problem=check
    )
    tts = TextToSpeech(settings, loader=tts_loader or indicf5_loader(), find_problem=check)
    return TestClient(create_app(settings, stt, tts))


def post_stt(client, audio=None, language="hi"):
    return client.post(
        "/stt",
        files={"audio": ("a.wav", make_wav() if audio is None else audio, "audio/wav")},
        data={"language": language},
    )


def post_tts(client, text="नमस्ते", language="hi"):
    return client.post("/tts", json={"text": text, "language": language})


# --- with nothing installed and nothing downloaded (the real checks) ---


def test_without_models_everything_is_503_with_a_reason(tmp_path):
    client = TestClient(create_app(settings_for(tmp_path)))

    health = client.get("/health").json()
    assert health["stt"]["ready"] is False
    assert health["stt"]["model"] == "ARTPARK-IISc/SraVaani-1.0"
    assert "not downloaded" in health["stt"]["detail"]
    assert health["tts"] == {
        "ready": False,
        "model": "ai4bharat/IndicF5",
        "detail": health["tts"]["detail"],
    }
    assert "ai4bharat/IndicF5" in health["tts"]["detail"]
    assert "charactr/vocos-mel-24khz" in health["tts"]["detail"]

    for response in (post_stt(client), post_tts(client)):
        assert response.status_code == 503
        assert "not downloaded" in response.json()["detail"]


# --- with fake models ---


def test_stt_returns_text(tmp_path):
    response = post_stt(client_for(settings_for(tmp_path)))
    assert response.status_code == 200
    assert response.json() == {"text": "नमस्ते"}


def test_tts_returns_24khz_mono_wav(tmp_path):
    response = post_tts(client_for(settings_for(tmp_path)))
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(response.content), "rb") as reader:
        assert (reader.getframerate(), reader.getnchannels(), reader.getsampwidth()) == (
            24_000,
            1,
            2,
        )
        assert reader.getnframes() == 3


def test_tts_uses_the_voice_of_the_language_and_spells_digits(tmp_path):
    model = FakeIndicF5()
    client = client_for(settings_for(tmp_path), tts_loader=indicf5_loader(model))
    assert post_tts(client, "पिन 41", "mr").status_code == 200
    call = model.calls[0]
    assert call["text"] == "पिन चार एक"
    assert call["ref_text"] == "reference mr"
    assert call["ref_audio_path"].endswith("mr.wav")


def test_english_tts_is_503_and_loads_nothing(tmp_path):
    loader = indicf5_loader()
    response = post_tts(client_for(settings_for(tmp_path), tts_loader=loader), "hello", "en")
    assert response.status_code == 503
    assert "no English voice" in response.json()["detail"]
    assert loader.loaded == []


def test_models_load_on_first_use_and_only_once(tmp_path):
    stt_loader, tts_loader = sravaani_loader(), indicf5_loader()
    client = client_for(settings_for(tmp_path), stt_loader, tts_loader)

    health = client.get("/health").json()
    assert health["stt"] == {"ready": True, "model": "ARTPARK-IISc/SraVaani-1.0", "detail": None}
    assert health["tts"] == {"ready": True, "model": "ai4bharat/IndicF5", "detail": None}
    assert stt_loader.loaded == [] and tts_loader.loaded == []

    for language in ("en", "hi", "mr"):
        assert post_stt(client, language=language).status_code == 200
    post_tts(client)
    post_tts(client, language="mr")
    assert stt_loader.loaded == ["sravaani-1.0"]
    assert tts_loader.loaded == ["indicf5"]


def test_each_language_can_use_its_own_model(tmp_path):
    settings = settings_for(
        tmp_path,
        stt_models={"en": "none", "hi": "whisper-small-vaani-hindi", "mr": "sravaani-1.0"},
    )
    loader = sravaani_loader()
    client = client_for(settings, stt_loader=loader)

    health = client.get("/health").json()["stt"]
    assert health["ready"] is True
    assert health["model"] == (
        "hi=ARTPARK-IISc/whisper-small-vaani-hindi; mr=ARTPARK-IISc/SraVaani-1.0"
    )
    assert health["detail"].startswith("en: ")

    assert post_stt(client, language="hi").status_code == 200
    assert post_stt(client, language="mr").status_code == 200
    assert post_stt(client, language="en").status_code == 503
    assert loader.loaded == ["whisper-small-vaani-hindi", "sravaani-1.0"]


def test_load_failure_is_reported_and_not_retried(tmp_path):
    stt_loader = sravaani_loader(error=MemoryError("not enough memory"))
    tts_loader = indicf5_loader(error=OSError("bad file"))
    client = client_for(settings_for(tmp_path), stt_loader, tts_loader)

    for _ in range(2):
        assert "failed to load" in post_stt(client).json()["detail"]
        assert post_tts(client).status_code == 503
    assert len(stt_loader.loaded) == 1 and len(tts_loader.loaded) == 1

    health = client.get("/health").json()
    assert health["stt"]["ready"] is False and "MemoryError" in health["stt"]["detail"]
    assert health["tts"]["ready"] is False and "OSError" in health["tts"]["detail"]


def test_inference_errors_never_expose_citizen_content(tmp_path, caplog, capsys):
    secret = "Aryan Sharma 9876543210"
    client = client_for(
        settings_for(tmp_path),
        sravaani_loader(FakeSraVaani(error=ValueError(secret))),
        indicf5_loader(FakeIndicF5(error=ValueError(secret))),
    )
    for response in (post_stt(client), post_tts(client, secret)):
        assert response.status_code == 503
        assert "ValueError" in response.json()["detail"]
        assert secret not in response.text
    output = capsys.readouterr()
    for logged in (caplog.text, output.out, output.err):
        assert "Aryan" not in logged and "9876543210" not in logged


def test_a_missing_voice_only_affects_its_language(tmp_path):
    settings = settings_for(tmp_path, voices_file=make_voices(tmp_path / "hi_only", ("hi",)))
    client = client_for(settings)
    health = client.get("/health").json()["tts"]
    assert health["ready"] is True and "'mr'" in health["detail"]
    assert post_tts(client, language="hi").status_code == 200
    assert post_tts(client, language="mr").status_code == 503


def test_disabled_models(tmp_path):
    settings = settings_for(
        tmp_path, stt_models={"en": "none", "hi": "none", "mr": "none"}, tts_model="none"
    )
    client = client_for(settings)
    health = client.get("/health").json()
    for part in ("stt", "tts"):
        assert health[part]["ready"] is False and health[part]["model"] is None
    assert post_stt(client).status_code == 503
    assert post_tts(client).status_code == 503


# --- request validation ---


@pytest.mark.parametrize(
    "audio",
    [
        b"",
        b"not a wav file at all",
        make_wav(rate=44_100),
        make_wav(channels=2),
        make_wav(width=1),
        make_wav(seconds=0),
        make_wav(seconds=30.1),
        make_wav()[:-100],
    ],
    ids=["empty", "junk", "44k", "stereo", "8bit", "no-frames", "too-long", "truncated"],
)
def test_bad_audio_is_400(tmp_path, audio):
    loader = sravaani_loader()
    response = post_stt(client_for(settings_for(tmp_path), stt_loader=loader), audio)
    assert response.status_code == 400
    assert isinstance(response.json()["detail"], str)
    assert loader.loaded == []


def test_exactly_30_seconds_is_accepted(tmp_path):
    assert post_stt(client_for(settings_for(tmp_path)), make_wav(seconds=30)).status_code == 200


def test_oversized_upload_is_413(tmp_path):
    response = post_stt(client_for(settings_for(tmp_path)), b"x" * 2_000_000)
    assert response.status_code == 413


def test_other_invalid_requests_are_400_with_a_string_detail(tmp_path):
    client = client_for(settings_for(tmp_path))
    responses = [
        post_stt(client, language="ta"),
        client.post("/stt", data={"language": "hi"}),
        post_tts(client, language="ta"),
        post_tts(client, text="   "),
        post_tts(client, text="a" * 2001),
        client.post("/tts", json={"text": "x"}),
    ]
    for response in responses:
        assert response.status_code == 400
        assert isinstance(response.json()["detail"], str)
