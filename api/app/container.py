"""Builds the long-lived objects the routes use. Tests pass replacements for the outside world."""
from __future__ import annotations

from fastapi import Request

from .config import Settings
from .english import English
from .extractors import Extractor, build_extractor
from .stores import Store, build_store, storage_name
from .vision import DocumentReader, build_reader
from .voice import Voice
from .whatsapp.processor import WhatsAppProcessor
from .whatsapp.queue import WhatsAppQueue
from .whatsapp.wati import WatiClient
from .workspace import Workspace

_BUILD = object()


class Container:
    def __init__(
        self,
        settings: Settings,
        store: Store | None = None,
        extractor: Extractor | None = None,
        reader: DocumentReader | None = _BUILD,
        voice: Voice | None = None,
        wati: WatiClient | None = None,
    ):
        self.settings = settings
        self.storage = store.name if store else storage_name(settings)
        # The store is built on first use, so a misconfiguration is reported per request.
        self.workspace = Workspace(
            (lambda: store) if store else (lambda: build_store(settings)), cache=not settings.serverless
        )
        self.extractor = extractor or build_extractor(settings)
        self.reader = build_reader(settings) if reader is _BUILD else reader
        self.voice = voice or Voice(settings)
        self.english = English(settings.groq_api_key, settings.groq_model)
        if wati is None and settings.wati_configured:
            wati = WatiClient(settings.wati_api_endpoint, settings.wati_api_token)
        self.wati = wati
        self.whatsapp = (
            WhatsAppProcessor(
                self.workspace, self.extractor, self.reader, wati, WhatsAppQueue(settings.data_dir)
            )
            if wati
            else None
        )


def container(request: Request) -> Container:
    return request.app.state.container
