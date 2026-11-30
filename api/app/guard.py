"""Request guards and log hygiene: no public access beyond the webhook, no secrets in logs."""
from __future__ import annotations

import hmac
import logging
import re
import traceback
from urllib.parse import parse_qsl, urlencode

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from .uploads import MAX_BYTES
from .voice import MAX_AUDIO_BYTES

WEBHOOK_PATH = "/whatsapp/webhook"
MULTIPART_OVERHEAD = 64 * 1024
BODY_LIMITS = {
    "/documents/upload": MAX_BYTES + MULTIPART_OVERHEAD,
    "/voice/transcribe": MAX_AUDIO_BYTES + MULTIPART_OVERHEAD,
}
DEFAULT_LIMIT = 256 * 1024
_SECRET = re.compile(r"((?:secret|token|apikey)=)[^&\s\"']+", re.IGNORECASE)
_LOCAL_HOST = re.compile(rb"(?:localhost|127\.0\.0\.1)(?::\d{1,5})?", re.IGNORECASE)
# Added by tunnels and reverse proxies. A browser on this computer calling the API sends none.
_FORWARDING_HEADERS = frozenset(
    (b"forwarded", b"x-forwarded-for", b"x-forwarded-host", b"x-forwarded-proto", b"x-real-ip", b"cf-connecting-ip")
)
log = logging.getLogger("janseva")


class RedactSecrets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _SECRET.sub(r"\1[redacted]", record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(
                _SECRET.sub(r"\1[redacted]", a) if isinstance(a, str) else a for a in record.args
            )
        return True


def install_log_hygiene() -> None:
    for name in ("uvicorn.access", "uvicorn.error"):
        logger = logging.getLogger(name)
        if not any(isinstance(f, RedactSecrets) for f in logger.filters):
            logger.addFilter(RedactSecrets())
    # httpx logs full request URLs at INFO; they can identify a citizen's message.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def _is_local(headers) -> bool:
    """Addressed to this computer by name, and not passed on by a tunnel or proxy."""
    hosts = [value for name, value in headers if name == b"host"]
    if len(hosts) != 1 or not _LOCAL_HOST.fullmatch(hosts[0]):
        return False
    return not any(name in _FORWARDING_HEADERS for name, _ in headers)


MIN_CODE = 12
# Never public: these list or describe everything.
_PRIVATE = ("/applications", "/docs", "/redoc", "/openapi.json")


API_PREFIX = "/api"


class StripPrefix:
    """One website address can serve the site and, under /api, this backend. Runs before every other check,
    so ``/api/x`` gets exactly the treatment of ``/x``. Edits the scope in place: the server logs from it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            path = scope["path"]
            if path == API_PREFIX or path.startswith(API_PREFIX + "/"):
                scope["path"] = path[len(API_PREFIX):] or "/"
                raw = scope.get("raw_path") or b""
                if raw.startswith(API_PREFIX.encode()):
                    scope["raw_path"] = raw[len(API_PREFIX):] or b"/"
        await self.app(scope, receive, send)


class PublicGate:
    """Outermost middleware. The app has no login, so any other request reaches only the webhook,
    unless an access code is configured for public hosting and the request carries it.

    The Host header alone is not enough: some tunnels rewrite it to localhost, hence the check
    for forwarding headers. The webhook still checks its own secret.
    """

    def __init__(self, app, access_code: str = "", origins: tuple[str, ...] = ()):
        self.app = app
        # A short code could be guessed, so it opens nothing.
        self._code = access_code.encode() if len(access_code) >= MIN_CODE else b""
        self._origins = {origin.encode() for origin in origins}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan" or _is_local(scope["headers"]):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 1008})
        if scope["method"] == "POST" and scope["path"] == WEBHOOK_PATH:
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/") or "/"
        if self._code and not path.startswith(_PRIVATE):
            headers = dict(scope["headers"])
            if scope["method"] == "OPTIONS" or (scope["method"] == "GET" and path == "/health"):
                return await self.app(scope, receive, send)
            if hmac.compare_digest(headers.get(b"x-access-code", b""), self._code):
                return await self.app(scope, receive, send)
            origin = headers.get(b"origin", b"")
            allow = {"Access-Control-Allow-Origin": origin.decode("latin-1"), "Vary": "Origin"} if origin in self._origins else {}
            return await JSONResponse({"detail": "An access code is needed"}, 401, headers=allow)(scope, receive, send)
        await JSONResponse({"detail": "Not Found"}, 404)(scope, receive, send)


class Guard:
    """Pure ASGI middleware: hides the webhook secret, limits body size, contains crashes."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/") or "/"
        if path == WEBHOOK_PATH:
            self._take_secret(scope)

        limit = BODY_LIMITS.get(path, DEFAULT_LIMIT)
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > limit:
            return await JSONResponse({"detail": "The request is too large"}, 413)(scope, receive, send)

        received = 0

        async def limited_receive():
            # A chunked request declares no length, so count what actually arrives.
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise HTTPException(413, "The request is too large")
            return message

        started = False

        async def tracked_send(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except Exception as error:
            # Type and location only: exception messages (and source lines) can quote citizen data.
            frames = " <- ".join(
                f"{frame.filename.rsplit(chr(92), 1)[-1].rsplit('/', 1)[-1]}:{frame.lineno} {frame.name}"
                for frame in reversed(traceback.extract_tb(error.__traceback__)[-6:])
            )
            log.error("Unhandled %s at %s", type(error).__name__, frames)
            if started:
                return
            await JSONResponse({"detail": "Internal server error"}, 500)(scope, receive, send)

    @staticmethod
    def _take_secret(scope) -> None:
        """Move ?secret= into request.state, mutating the scope the server later logs from."""
        pairs = parse_qsl(scope.get("query_string", b"").decode("latin-1"), keep_blank_values=True)
        secret = next((value for key, value in pairs if key == "secret"), "")
        scope.setdefault("state", {})["webhook_secret"] = secret
        scope["query_string"] = urlencode([(k, v) for k, v in pairs if k != "secret"]).encode("ascii")
