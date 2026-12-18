"""Configuration from the environment and api/.env. Secrets never leave the backend."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

API_DIR = Path(__file__).resolve().parent.parent
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
# Groq's vision docs (checked 2026-11) list this as a preview model with JSON mode.
DEFAULT_GROQ_VISION_MODEL = "qwen/qwen3.8-27b"
# The real-time voice, and one that speaks Marathi. The same models as render.yaml.
DEFAULT_TTS_MODEL = "eleven_v4_turbo"
DEFAULT_STT_MODEL = "scribe_v3"
DEFAULT_SPEECH_URL = "http://127.0.0.1:8100"


@dataclass(frozen=True)
class Settings:
    groq_api_key: str = field(default="", repr=False)
    groq_model: str = DEFAULT_GROQ_MODEL
    groq_vision_model: str = DEFAULT_GROQ_VISION_MODEL
    groq_send_document_images: bool = True
    supabase_url: str = ""
    supabase_secret_key: str = field(default="", repr=False)
    supabase_service_role_key: str = field(default="", repr=False)
    pdf_font_path: str = ""
    speech_url: str = DEFAULT_SPEECH_URL
    elevenlabs_api_key: str = field(default="", repr=False)
    elevenlabs_voice_id: str = ""
    elevenlabs_tts_model: str = DEFAULT_TTS_MODEL
    elevenlabs_stt_model: str = DEFAULT_STT_MODEL
    wati_api_endpoint: str = field(default="", repr=False)
    wati_api_token: str = field(default="", repr=False)
    wati_webhook_secret: str = field(default="", repr=False)
    # Open to everyone. Otherwise only this computer can use the API, even through a tunnel.
    public: bool = False
    web_origins: tuple[str, ...] = ()
    data_dir: Path = API_DIR / "data"
    # Vercel: several short-lived copies of the backend, and only /tmp can be written to.
    serverless: bool = False

    @property
    def supabase_key(self) -> str:
        return self.supabase_secret_key or self.supabase_service_role_key

    @property
    def use_supabase(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    @property
    def wati_configured(self) -> bool:
        return bool(self.wati_api_endpoint and self.wati_api_token)


def clean_supabase_url(url: str) -> str:
    """Accept the forms people copy: quoted, without https://, or with the /rest/v1 API path."""
    url = url.strip().strip("'\"").strip().rstrip("/")
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    for suffix in ("/rest/v1", "/storage/v1"):
        url = url.removesuffix(suffix)
    return url.rstrip("/")


def load_settings(env_file: Path | None = None) -> Settings:
    """Real environment variables win over api/.env. os.environ is not modified."""
    values = {k: v for k, v in dotenv_values(env_file or API_DIR / ".env").items() if v}
    values.update({k: v for k, v in os.environ.items() if v})

    def get(name: str, default: str = "") -> str:
        # Hosting dashboards have a box for the value alone; a whole "NAME=value" line is often pasted there.
        return (values.get(name) or "").strip().removeprefix(f"{name}=").strip() or default

    return Settings(
        groq_api_key=get("GROQ_API_KEY"),
        groq_model=get("GROQ_MODEL", DEFAULT_GROQ_MODEL),
        groq_vision_model=get("GROQ_VISION_MODEL", DEFAULT_GROQ_VISION_MODEL),
        groq_send_document_images=get("GROQ_SEND_DOCUMENT_IMAGES", "true").lower() not in ("0", "false", "no", "off"),
        supabase_url=clean_supabase_url(get("SUPABASE_URL")),
        supabase_secret_key=get("SUPABASE_SECRET_KEY"),
        supabase_service_role_key=get("SUPABASE_SERVICE_ROLE_KEY"),
        pdf_font_path=get("PDF_FONT_PATH"),
        speech_url=get("SPEECH_URL", DEFAULT_SPEECH_URL).rstrip("/"),
        elevenlabs_api_key=get("ELEVENLABS_API_KEY"),
        elevenlabs_voice_id=get("ELEVENLABS_VOICE_ID"),
        elevenlabs_tts_model=get("ELEVENLABS_TTS_MODEL", DEFAULT_TTS_MODEL),
        elevenlabs_stt_model=get("ELEVENLABS_STT_MODEL", DEFAULT_STT_MODEL),
        wati_api_endpoint=get("WATI_API_ENDPOINT").rstrip("/"),
        # The WATI dashboard shows the token with a "Bearer " prefix; accept either form.
        wati_api_token=get("WATI_API_TOKEN").removeprefix("Bearer ").strip(),
        wati_webhook_secret=get("WATI_WEBHOOK_SECRET"),
        public=bool(get("VERCEL")) or get("PUBLIC_API").lower() in ("1", "true", "yes", "on"),
        web_origins=tuple(o.strip().rstrip("/") for o in get("WEB_ORIGINS").split(",") if o.strip()),
        data_dir=Path("/tmp/janseva") if get("VERCEL") else API_DIR / "data",
        serverless=bool(get("VERCEL")),
    )
