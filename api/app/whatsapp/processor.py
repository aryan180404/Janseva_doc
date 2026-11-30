"""What happens to a citizen's WhatsApp message, run in the background.

An application is chosen by the sender's mobile number. With none or several, the application id
is asked for; nothing is ever guessed. Message content is never logged.
"""
from __future__ import annotations

import logging
import re
import threading

from fastapi import HTTPException

from .. import dialogue, document_actions, intents, services, stages
from ..extractors import Extractor
from ..images import ImageError, to_jpeg
from ..messages import t
from ..normalize import text_key
from ..vision import DocumentReader, VisionError
from ..workspace import Application, Workspace
from .events import Inbound
from .queue import WhatsAppQueue
from .wati import WatiClient, WatiError

APPLICATION_ID = re.compile(r"(?<![0-9A-Za-z])JS-([0-9a-f]{16})(?![0-9A-Za-z])", re.IGNORECASE)
LANGUAGES = ("en", "hi", "mr")
_PHOTO_WORDS = {text_key(w) for w in "photo photograph selfie फोटो फ़ोटो छायाचित्र".split()}
_RESIDENCE_WORDS = {
    text_key(w) for w in "residence residency address proof bill निवास रहिवासी रहिवासाचा पत्ता पत्त्याचा पता पते पुरावा प्रमाण".split()
}
log = logging.getLogger("janseva.whatsapp")


def _type_from_words(text: str) -> str | None:
    words = set(text_key(text).split())
    photo, residence = bool(words & _PHOTO_WORDS), bool(words & _RESIDENCE_WORDS)
    if photo == residence:
        return None
    return "photograph" if photo else "residence_proof"


def _type_from_reply(text: str) -> str | None:
    """The answer to "1 for proof of residence, 2 for photograph"."""
    key, choice = text_key(text), intents.detect(text)
    if key == "1" or choice == "choose_current":
        return "residence_proof"
    if key == "2" or choice == "choose_proposed":
        return "photograph"
    return _type_from_words(text)


def _extension(content: bytes) -> str | None:
    if content.startswith(b"%PDF-"):
        return ".pdf"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    return None


class WhatsAppProcessor:
    def __init__(
        self, workspace: Workspace, extractor: Extractor, reader: DocumentReader | None, client: WatiClient,
        queue: WhatsAppQueue,
    ):
        self._workspace = workspace
        self._extractor = extractor
        self._reader = reader
        self._client = client
        self.queue = queue
        self._lock = threading.Lock()  # one message at a time keeps each sender's order

    def run_pending(self) -> None:
        with self._lock:
            attempted: set[str] = set()
            while True:
                jobs = [job for job in self.queue.pending() if job[0] not in attempted]
                if not jobs:
                    return
                message_id, payload = jobs[0]
                attempted.add(message_id)
                try:
                    self._handle(Inbound(**payload))
                except Exception as error:  # a failed job stays queued; never log its content
                    log.warning("WhatsApp job failed: %s", type(error).__name__)
                    self.queue.failed_attempt(message_id)
                else:
                    self.queue.done(message_id)

    def _handle(self, message: Inbound) -> None:
        sender = self.queue.sender(message.wa_id)
        reply = self._respond(message, sender)
        try:
            self._client.send_message(message.wa_id, reply)
        except WatiError as error:
            log.warning("WhatsApp reply was not accepted: %s", type(error).__name__)
            sender["prompted"] = ""  # never seen, so a later "yes" must not count
        self.queue.save_sender(message.wa_id, sender)

    # choosing the application

    def _load(self, application_id: str) -> Application | None:
        try:
            return self._workspace.load(application_id)
        except HTTPException:
            return None

    def _active(self, mobile: str) -> list[dict]:
        return [r for r in self._workspace.store.find_by_mobile(mobile) if r["status"] != "confirmed"]

    def _application_for(self, sender: dict, mobile: str) -> Application | None:
        active = [r["id"] for r in self._active(mobile)]
        linked = self._load(sender["application_id"]) if sender.get("application_id") else None
        if linked is not None and linked.fields["mobile"]["value"] not in (None, mobile):
            linked = None
        if linked is not None:
            if linked.id in active or not active or linked.record["status"] != "confirmed":
                return linked
        if len(active) == 1:
            return self._load(active[0])
        return None

    def _languages(self, mobile: str) -> tuple[str, ...]:
        found = {r["language"] for r in self._workspace.store.find_by_mobile(mobile)}
        return tuple(found) if len(found) == 1 else LANGUAGES

    def _prompted(self, sender: dict, application: Application, lead: str) -> str:
        """The current question, remembered as the one this sender has been asked."""
        sender["prompted"] = stages.signature(application)
        sender["prompted_for"] = application.id
        return f"{lead} {stages.prompt(application)}"

    # messages

    def _respond(self, message: Inbound, sender: dict) -> str:
        mobile = message.wa_id[-10:]
        media = (
            {"wati_id": message.wati_id, "message_id": message.message_id, "caption": message.text}
            if message.kind in ("image", "document")
            else None
        )

        quoted = APPLICATION_ID.search(message.text) if message.kind == "text" else None
        if quoted:
            application = self._load("JS-" + quoted.group(1).lower())
            if application is None or application.fields["mobile"]["value"] not in (None, mobile):
                # The same answer either way, so ids cannot be probed.
                return " ".join(t("wa_not_found", lang) for lang in self._languages(mobile))
            sender["application_id"] = application.id
            waiting = sender.pop("pending_media", None)
            sender.pop("awaiting_application_id", None)
            if waiting:
                return self._media(application, sender, waiting)
            return self._prompted(sender, application, t("wa_linked", application.language))

        application = self._application_for(sender, mobile)
        if message.kind == "other":
            languages = (application.language,) if application else self._languages(mobile)
            return " ".join(t("wa_unsupported", lang) for lang in languages)
        if application is None:
            sender["awaiting_application_id"] = True
            sender["prompted"] = ""
            if media:
                sender["pending_media"] = media
            return " ".join(t("wa_ask_application", lang) for lang in self._languages(mobile))
        sender.pop("awaiting_application_id", None)

        if media:
            return self._media(application, sender, media)

        waiting = sender.get("pending_media")
        if waiting and waiting.get("awaiting_type"):
            document_type = _type_from_reply(message.text)
            if document_type is None:
                return t("wa_ask_type", application.language)
            sender.pop("pending_media")
            return self._media(application, sender, waiting, document_type)

        heard = sender.get("prompted", "") if sender.get("prompted_for") == application.id else ""
        result = dialogue.send_message(
            self._workspace, self._extractor, application.id, message.text, "text", heard_signature=heard
        )
        sender["prompted"] = self._workspace.load(application.id).state.get("asked") or ""
        sender["prompted_for"] = application.id
        return result["reply"]

    def _classify(self, content: bytes, extension: str, caption: str) -> str | None:
        named = _type_from_words(caption)
        if named:
            return named
        if extension == ".pdf":
            return "residence_proof"  # a photograph has to be an image
        if self._reader is not None:
            try:
                return self._reader.classify(to_jpeg(content, longest_side=1024))
            except (VisionError, ImageError):
                return None
        return None

    def _media(self, application: Application, sender: dict, media: dict, document_type: str | None = None) -> str:
        language = application.language
        try:
            content = self._client.download_media(media.get("wati_id", ""), media.get("message_id", ""))
        except WatiError as error:
            log.warning("WhatsApp media download failed: %s", type(error).__name__)
            return self._prompted(sender, application, t("wa_media_failed", language))
        extension = _extension(content)
        if extension is None:
            return self._prompted(sender, application, t("wa_media_failed", language))
        document_type = document_type or self._classify(content, extension, media.get("caption", ""))
        if document_type is None:
            sender["pending_media"] = {**media, "awaiting_type": True}
            sender["prompted"] = ""
            return t("wa_ask_type", language)
        try:
            stored = document_actions.upload(
                self._workspace, self._reader, application.id, document_type, f"whatsapp{extension}", content,
                channel="whatsapp",
            )
        except HTTPException:
            return self._prompted(sender, application, t("wa_media_failed", language))
        if document_type == "residence_proof":
            document_actions.extract(self._workspace, self._reader, application.id, stored["document_id"])
        application = self._workspace.load(application.id)
        label = services.document_types(application.service)[document_type]["label"][language]
        return self._prompted(sender, application, t("wa_received", language, label=label))
