"""WATI API v3 client.

Routes from docs.wati.io (checked 2026-11-30), all with "Authorization: Bearer <token>":
- POST {base}/conversations/messages/text                JSON {"target": number, "text": ...}
- POST {base}/conversations/messages/file                multipart: target, file, caption
- GET  {base}/conversations/messages/file/{message_id}   the media of a message, as binary
{base} is https://<WATI API host>/api/ext/v3 (no tenant id). "target" is digits with country code.

A 200 carries {"message": {...}} and means WATI accepted the message, not that it was delivered.
Later failures are reported by "Session Message Failed" webhooks, status events this project ignores.

Not stated in the docs: whether {message_id} is the webhook's "id" or its "whatsappMessageId"
(both are tried, "id" first), and what a closed 24-hour window returns.
"""
from __future__ import annotations

from urllib.parse import quote, urlsplit

import httpx

from .. import aadhaar

API_PATH = "/api/ext/v3"
TIMEOUT_SECONDS = 30.0
MAX_MEDIA_BYTES = 10 * 1024 * 1024
MAX_MESSAGE = 4096


class WatiError(Exception):
    """Message is safe to show: no token, URL or citizen content."""


def api_base(endpoint: str) -> str:
    """WATI_API_ENDPOINT as the dashboard shows it (".../api/ext/v3"), or just the host."""
    parts = urlsplit(endpoint.strip())
    return f"{parts.scheme}://{parts.netloc}{API_PATH}"


class WatiClient:
    def __init__(self, endpoint: str, token: str, client: httpx.Client | None = None):
        self._base = api_base(endpoint)
        self._headers = {"Authorization": f"Bearer {token}"}
        self._client = client or httpx.Client()

    def _send(self, kind: str, **kwargs) -> None:
        try:
            response = self._client.post(
                f"{self._base}/conversations/messages/{kind}",
                headers=self._headers, timeout=TIMEOUT_SECONDS, **kwargs,
            )
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
            raise WatiError("could not connect to WATI") from None
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            body = {}
        # "message" is the sent message on success and an error string on failure.
        sent = body.get("message")
        reasons = [sent.get("failed_detail")] if isinstance(sent, dict) else [sent, body.get("error")]
        detail = next((r for r in reasons if isinstance(r, str) and r.strip()), "")
        detail = aadhaar.redact(" ".join(detail.split()))[:200]
        if not response.is_success:
            raise WatiError(f"HTTP {response.status_code}" + (f": {detail}" if detail else ""))
        refused = any(body.get(key) is False for key in ("ok", "result", "success"))
        if refused or not isinstance(sent, dict) or sent.get("failed_detail"):
            raise WatiError(detail or "WATI did not accept the message")

    def send_message(self, number: str, text: str) -> None:
        self._send("text", json={"target": number, "text": text[:MAX_MESSAGE]})

    def send_file(self, number: str, filename: str, content: bytes, mime_type: str, caption: str) -> None:
        self._send(
            "file", data={"target": number, "caption": caption}, files={"file": (filename, content, mime_type)}
        )

    def _fetch(self, url: str) -> bytes | None:
        try:
            with self._client.stream("GET", url, headers=self._headers, timeout=TIMEOUT_SECONDS) as response:
                if response.status_code != 200 or "application/json" in response.headers.get("content-type", ""):
                    return None
                content = bytearray()
                for chunk in response.iter_bytes():
                    content += chunk
                    if len(content) > MAX_MEDIA_BYTES:
                        raise WatiError("the file is larger than 10 MB")
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
            raise WatiError("could not connect to WATI") from None
        return bytes(content) or None

    def download_media(self, *message_ids: str) -> bytes:
        """The file of a received message, by the first of its ids that WATI recognises."""
        for message_id in dict.fromkeys(message_ids):
            if not message_id.strip("."):  # empty, or a dot segment that would change the route
                continue
            content = self._fetch(f"{self._base}/conversations/messages/file/{quote(message_id, safe='')}")
            if content is not None:
                return content
        raise WatiError("the file could not be downloaded")
