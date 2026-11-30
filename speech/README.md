# Speech service

Speech-to-text with a Vaani-trained model and text-to-speech with IndicF5, as a separate local process on
http://127.0.0.1:8100 (contract: `docs/API.md`, "Amendments v0.2" section D).

**Status: no model has been downloaded or run.** The service and its tests work without models; every
speech request answers 503 until the steps below are done. The code that calls the real models follows
their model cards but is unverified.

| Endpoint | Result |
|---|---|
| `GET /health` | `{"stt": {"ready", "model", "detail"}, "tts": {...}}` |
| `POST /stt` (multipart `audio`, `language`) | `{"text"}`. 16 kHz mono 16-bit WAV, 30 s at most |
| `POST /tts` `{"text", "language"}` | `audio/wav`, 24 kHz mono. `hi` and `mr` only; `en` is 503 |

Errors are `{"detail": string}`: 400 or 413 for a bad request, 503 when a model cannot serve it.
`ready` means "can be loaded or is loaded"; for speech-to-text, for at least one language. Models load on the
first request, so that request is slow.

## Models

Vaani is a speech **dataset** (IISc and ARTPARK). These are the ASR models ARTPARK-IISc trained on it that
cover English, Hindi or Marathi. Sizes in bytes, read 2026-11-30.

| Repository | en | hi | mr | Size | Licence | Access | Here |
|---|---|---|---|---|---|---|---|
| `ARTPARK-IISc/SraVaani-1.0` | yes | yes | yes | 909,329,258 | MIT | gated | **default** |
| `ARTPARK-IISc/SraVaani-0.5-live` | yes | yes | yes | 898,629,489 | MIT | gated | option |
| `ARTPARK-IISc/whisper-small-vaani-hindi` | | yes | | 968,903,312 | Apache-2.0 | open | option |
| `ARTPARK-IISc/whisper-medium-vaani-hindi` | | yes | | 3,057,452,465 | Apache-2.0 | open | option |
| `ARTPARK-IISc/whisper-large-v3-vaani-hindi` | | yes | | 6,176,131,976 | Apache-2.0 | open | option, too slow on CPU |
| `ARTPARK-IISc/whisper-tiny-vaani-hindi` | | yes | | 151,061,672 (weights) | Apache-2.0 | open | no |
| `ARTPARK-IISc/Vaani-FastConformer-Hindi` | | yes | | 1,753,825,280 | MIT | gated | no (needs NeMo) |
| `ARTPARK-IISc/gemma4-e2b-vaani-asr-s2t-t2t` | yes | yes | yes | 10,208,852,910 (weights) | Gemma | gated | no (too big) |

No Marathi or English Vaani Whisper model was listed. Word error rates published on the model cards (not
checked here; lower is better):

- SraVaani-1.0: Hindi 12.4, Marathi 19.7 averaged over test sets (Vaani test set: 10.8 and 33.4).
  English 14.8, Vaani test set only.
- SraVaani-0.5-live at its highest-latency setting: Hindi 18.0, English 24.6.
- whisper-large-v3-vaani-hindi: 7.4 to 25.1. whisper-small-vaani-hindi: 11.3 to 32.5.

**Text-to-speech: `ai4bharat/IndicF5`** (weights 1,402,789,408 bytes; MIT on Hugging Face; gated).
It covers as, bn, gu, hi, kn, ml, mr, or, pa, ta, te. **No English.** It copies a reference clip, so it needs
audio plus that clip's exact transcript (`voices.json`; only use voices you have permission to use). It also
needs the open vocoder `charactr/vocos-mel-24khz` (54,366,452 bytes, MIT).

## This computer

Checked 2026-11-30: Intel Core Ultra 7 256V (8 cores), 15.5 GB RAM (only 1.3 GB free at the time),
Intel Arc 140V integrated graphics, **no NVIDIA GPU**, 308 GB free on C:. The model code picks CUDA or CPU,
so everything would run on the CPU.

Speeds below are **estimates, not measurements**:

- Disk: fine.
- Memory: expect about 4 to 5 GB with both models loaded. Close other programs first.
- Speech-to-text (SraVaani): probably a few seconds or less for a 10 s recording. Usable.
- IndicF5: probably **1 to 3 minutes for one short sentence**. Not usable for a live conversation.
  For comparison, the F5-TTS paper (the architecture IndicF5 uses) reports 3.1 s to make 10 s of speech on an
  NVIDIA RTX 3090. For live demos set `SPEECH_TTS_MODEL=none` so the web app uses the browser voice.

## Setup

Needs the owner's approval (downloads) and the owner's own Hugging Face account (terms and token).

| Download | Size |
|---|---|
| Python packages (`requirements-ml.txt`, 130 wheels or archives) | about 502 MB |
| IndicF5 code (git) | about 5 MB |
| SraVaani-1.0, IndicF5, Vocos, two reference clips | 2,367,854,773 bytes (2.37 GB) |

You also need Python 3.10 (uv fetches it, about 21 MB), [uv](https://docs.astral.sh/uv/) and git.

1. The owner signs in on huggingface.co and accepts the conditions on
   https://huggingface.co/ARTPARK-IISc/SraVaani-1.0 and https://huggingface.co/ai4bharat/IndicF5 (this
   includes agreeing to share their Hugging Face account information; approval is automatic), then creates a
   **read** token.
2. In PowerShell, from `speech/`:

   ```powershell
   uv venv .venv --python 3.10
   uv pip install --python .venv -r requirements-ml.txt
   .venv\Scripts\hf auth login                              # the owner pastes the token
   .venv\Scripts\python scripts\download_models.py          # prints the plan only
   .venv\Scripts\python scripts\download_models.py --yes    # downloads
   ```

3. **Before the first run, read the downloaded code.** These repositories execute their own Python
   (`trust_remote_code`), and it is gated, so nobody has reviewed it for this project. Look in
   `models\hub\models--*\snapshots\*\` at `model.py` and the `*_sravaani.py` files for network calls,
   files written and text printed. Revisions are pinned in `app/registry.py`.
4. Start it and check:

   ```powershell
   .venv\Scripts\python -m app
   # in a second window
   Invoke-RestMethod http://127.0.0.1:8100/health
   curl.exe -F language=hi -F "audio=@test-16k-mono.wav" http://127.0.0.1:8100/stt
   curl.exe -H "Content-Type: application/json" --data-binary "@request.json" -o out.wav http://127.0.0.1:8100/tts
   ```

   `request.json` (saved as UTF-8): `{"text": "आपका नाम क्या है?", "language": "hi"}`.
   **Listen to `out.wav` and check the words.** A wrong IndicF5 setup can produce fluent but wrong speech.

Open-model alternative for Hindi speech-to-text only, with no terms to accept:
`scripts\download_models.py --only whisper-small-vaani-hindi --yes`, then set
`SPEECH_STT_MODEL_HI=whisper-small-vaani-hindi`.

The service itself never downloads anything: it runs the model libraries in offline mode.

## Settings (environment variables)

| Name | Default | Values |
|---|---|---|
| `SPEECH_STT_MODEL_EN`, `_HI`, `_MR` | `sravaani-1.0` | `sravaani-1.0`, `sravaani-0.5-live`, `whisper-{small,medium,large-v3}-vaani-hindi` (hi only), `none` |
| `SPEECH_TTS_MODEL` | `indicf5` | `indicf5`, `none` |
| `SPEECH_DEVICE` | `auto` | `auto`, `cpu`, `cuda` (speech-to-text; IndicF5 chooses itself) |
| `SPEECH_HUB_DIR` | `speech/models/hub` | model cache folder |
| `SPEECH_VOICES_FILE` | `speech/voices.json` | reference voices; clips are relative to it |

With `none`, or any model missing, the backend falls back as the contract says (Groq Whisper, then the
browser; browser voice for speech output).

## Tests

No model, torch or weights needed.

```powershell
uv venv .venv-test --python 3.10
uv pip install --python .venv-test -r requirements-dev.txt
.venv-test\Scripts\python -m pytest
```

## Behaviour worth knowing

- **Digits are read one at a time** (`411001` becomes "four one one zero zero one" in Hindi or Marathi),
  because IndicF5 is reported to skip numerals and citizens confirm values by ear.
- Recordings are written to a temporary file for SraVaani and deleted at once. The service does not log
  spoken text, and hides what IndicF5's code prints during synthesis.
- One transcription and one synthesis run at a time. Callers need their own timeout.
- A model that fails to load stays failed until the service restarts.

## Known gaps

- **No English text-to-speech.** The browser voice covers it. `ARTPARK-IISc/DhVaani-0.5` lists en, hi and mr
  but is non-commercial (CC-BY-NC-4.0), gated and not integrated.
- Latin-script words (names, "PDF") inside Hindi or Marathi replies may be mispronounced by IndicF5.
- SraVaani documents no way to choose the output language, so `language` only selects the model. Whether it
  writes English in Latin script, and numbers as digits or words, is unknown.
- The Hindi reference voice is a Punjabi clip, as in AI4Bharat's own example. Marathi uses a Marathi clip.
  Both come from the IndicF5 GitHub repository, which has no licence file.
- IndicF5's model card now recommends a newer model (`bodhan-ai/indic-speak`). Not evaluated; the owner chose
  IndicF5.

## Not verified

- Installing `requirements-ml.txt` (resolved from package metadata only; the IndicF5 git package itself was
  not resolved).
- Loading and calling any model, including whether SraVaani works with `transformers` 4.49.0 (pinned for
  IndicF5) and torch 2.8.0, and its fp16 weights on CPU.
- IndicF5 on Windows: its code uses `torch.compile`; the service asks torch to fall back if that fails.
- Speed, memory use and output quality.

## Sources

- https://huggingface.co/ARTPARK-IISc (and each model page above)
- https://huggingface.co/ai4bharat/IndicF5 (discussions 44 and 47 for numerals and the wrong-package issue)
- https://github.com/AI4Bharat/IndicF5 and https://huggingface.co/spaces/ai4bharat/IndicF5
- https://arxiv.org/abs/2410.06885 (F5-TTS speed), https://arxiv.org/abs/2608.08235 (SraVaani)
