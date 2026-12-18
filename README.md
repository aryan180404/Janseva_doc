# JanSeva AI

> **Prototype.** This is a student prototype by Aryan Agarwal (College of Engineering Pune, COEP), built to demonstrate capability. It is not a production system. All demo data is made up; submission is simulated.

**[▶ Watch the demo video](https://youtu.be/gVIQwsYvDH8?si=TmrvQJsHPE23uB2G)** · **[Try it live](https://aryanjanseva123.vercel.app/)**

JanSeva helps people in India prepare an **income certificate, domicile certificate or ration card** application by
talking, in **English, Hindi or Marathi**.

> **This is meant to be integrated on a real phone call.** The caller dials a number, JanSeva asks what they need, and
> a message with a link opens the form that fills in while they talk. This project has no phone line yet, so the
> website stands in for the caller's own phone: the call, the messages and the form are all acted out on screen. The
> conversation is driven by one endpoint (`POST /ai/next-question`) and plain audio in and out, so a telephony
> provider can take the place of the browser.

## Problem and scope

Getting a basic certificate in India often means complex forms, language barriers, document requirements and several office visits. JanSeva replaces the form with one phone call. The MVP is deliberately scoped to **3 services** (income certificate, domicile certificate, ration card) and **2 documents** (a proof of residence and a photograph). Each decision is recorded in `docs/BRIEF.md`.

**How it works**
- **Voice:** speech-to-text with ElevenLabs Scribe, falling back to Groq Whisper and then the browser. Speech output uses ElevenLabs, falling back to the browser's voice. The caller can cut in at any time.
- **Understanding:** Groq `openai/gpt-oss-120b` reads each answer into form fields, with a rule-based fallback for English, Hindi and Marathi. The model only interprets; code decides what is saved.
- **Document checks (vision AI):** a Groq vision model reads the uploaded proof of residence and compares its **name, date of birth, address and pincode** with what the caller said. Every mismatch is flagged and must be settled before the form can be submitted.
- **Storage:** each application is stored in Supabase Postgres with Row Level Security turned on and no public policies, so only the backend can read or write it (`supabase/migrations/0001_init.sql`).

## The user journey

1. **Call**: JanSeva asks for the language in all three languages, then the form. The caller can cut in at any time.
2. **Message**: a message arrives with a link to the form.
3. **Form**: the call carries on while each answer is written in. Answers can also be typed, and corrected by voice
   ("my name is Asha, not Usha", "five members instead of four", "go back").
4. **Documents**: a proof of residence and a photograph, at any point. Differences from what was said are shown and
   must be settled before submitting.
5. **Submit**: the form is marked submitted, and a message gives the visit instruction and the PDF.

Submission is **simulated**. Nothing is sent to a government office, requirements are drafts that have not been checked
against official rules, and the office in the visit message is a placeholder.

## Run with Docker

```powershell
docker compose up --build
```

Open http://localhost:3000 in Chrome or Edge and allow the microphone. Browsers allow the microphone only on
`localhost` or a secure `https` address.

No keys are needed. To use some, first copy the settings file and fill in what you have:

```powershell
Copy-Item .env.example .env
```

Only port 3000 is open: the site passes `/api` on to the backend. There is no login, so anyone who can reach that port
can use the app and the keys given to it.

## Run without Docker

Needs Python 3.14 with [uv](https://docs.astral.sh/uv/), and Node 22 or newer.

```powershell
uv venv api\.venv
```

```powershell
uv pip install --python api\.venv -r api\requirements.txt
```

```powershell
npm --prefix web ci
```

Then, in two windows:

```powershell
api\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir api --host 127.0.0.1 --port 8000
```

```powershell
npm --prefix web run dev
```

## Put it online: Vercel

`vercel.json` deploys two services on one address: `web` (the site, `/`) and `api` (the backend, `/api`). Live at
https://aryanjanseva123.vercel.app/.

1. Add New > Project > this repository. **Root Directory**: the repository itself, not `web`.
2. Environment variables: `SUPABASE_URL`, `SUPABASE_SECRET_KEY`,
   `GROQ_API_KEY`, `GROQ_MODEL`, `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_TTS_MODEL`,
   `ELEVENLABS_STT_MODEL`. Do not set `NEXT_PUBLIC_API_URL`.
3. Deploy and share the address.

**Anyone who finds the address can use your paid Groq and ElevenLabs keys and your Supabase storage.** Set spending limits,
and pause the Vercel project after a demo. The list of all applications stays closed.

Limits there: Supabase is required; files other than photos must be under 4 MB; the PDF uses the bundled font
`api/app/fonts/NotoSansDevanagari.ttf` (SIL Open Font License, `OFL.txt` beside it; one weight, so no bold). Vercel may run several copies of the backend, and each only
guards against its own overlapping changes, so two changes to one application at the same moment can lose one.
If a call ends with "Storage error: Supabase ... could not connect", open `/api/health?check=storage` on
the site: it tries Supabase and names the cause. Usually `SUPABASE_URL` is wrong (it must be the Project URL,
`https://<project-ref>.supabase.co`, from Project Settings > API) or the free project is paused (restore it in
the Supabase dashboard). Redeploy after changing a variable.
`render.yaml` is an alternative for the backend, as one always-on server (set `PUBLIC_API` to `true`).

## Keys: `api/.env`

Never commit this file; `.gitignore` already leaves it out. Restart the backend after editing.

| To get | Fill in |
|---|---|
| Understanding answers and reading documents (Groq) | `GROQ_API_KEY` |
| Natural voice and speech-to-text (ElevenLabs) | `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` |
| Storage in Supabase | `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, after running `supabase/migrations/0001_init.sql` |
| WhatsApp through WATI (optional) | `WATI_API_ENDPOINT`, `WATI_API_TOKEN`, `WATI_WEBHOOK_SECRET` |

Without keys it still runs: built-in rules, local files and the browser's own voice.

## Layout

| Folder | What |
|---|---|
| `api/` | FastAPI backend: conversation, corrections, documents, PDF, speech |
| `web/` | Next.js site: the phone call, messages and live form |
| `supabase/` | Database migration |
| `speech/` | Optional local speech models (Vaani, IndicF5), not needed |
| `docs/` | `BRIEF.md` (brief and decisions), `API.md` (contract) |

## Tests

```powershell
Push-Location api; .\.venv\Scripts\python.exe -m pytest -q; Pop-Location
```

```powershell
npm --prefix web run typecheck
```

## Before real use

- There is **no login**: anyone with the site's address can use it. Do not collect real people's details.
- Use made-up details: audio, answers and documents go to ElevenLabs and Groq.
- Hindi and Marathi wording needs a native speaker's check.
- The WhatsApp code has received a message but has not completed a full exchange.
- The Docker setup is started without keys on GitHub at every push (`.github/workflows/docker.yml`).