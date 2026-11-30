"""FastAPI application. Run from api/: uvicorn app.main:app --host 127.0.0.1 --port 8000"""
from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import Settings, load_settings
from .container import Container
from .guard import Guard, PublicGate, StripPrefix, install_log_hygiene
from .pdf import PdfError
from .routes import applications, documents, meta, voice, whatsapp
from .stores import StoreError

ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]


@asynccontextmanager
async def _lifespan(app: FastAPI):
    install_log_hygiene()
    processor = app.state.container.whatsapp
    if processor is not None:  # finish WhatsApp jobs left over from before a restart
        threading.Thread(target=processor.run_pending, daemon=True).start()
    yield


def _validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
    # Field names and reasons only; the submitted values are not echoed back.
    parts = []
    for item in error.errors()[:5]:
        where = ".".join(str(p) for p in item["loc"] if p not in ("body", "query", "path"))
        parts.append(f"{where}: {item['msg']}" if where else item["msg"])
    return JSONResponse({"detail": "; ".join(parts) or "Invalid request"}, status_code=422)


def _store_error(_: Request, error: StoreError) -> JSONResponse:
    return JSONResponse({"detail": f"Storage error: {error}"}, status_code=502)


def _pdf_error(_: Request, error: PdfError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=503)


def create_app(settings: Settings | None = None, **replacements) -> FastAPI:
    """``replacements`` are Container arguments (store, extractor, reader, voice, wati)."""
    install_log_hygiene()
    app = FastAPI(title="JanSeva AI prototype", version="0.3", lifespan=_lifespan)
    settings = settings or load_settings()
    origins = [*ORIGINS, *settings.web_origins]
    app.state.container = Container(settings, **replacements)
    app.add_middleware(Guard)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )
    app.add_middleware(PublicGate, access_code=settings.access_code, origins=tuple(origins))  # outside CORS, which answers preflights
    app.add_middleware(StripPrefix)  # added last, so it runs first
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StoreError, _store_error)
    app.add_exception_handler(PdfError, _pdf_error)
    for module in (meta, applications, documents, voice, whatsapp):
        app.include_router(module.router)
    return app


app = create_app()
