"""WATI webhook and sending, with the WATI API mocked."""
import asyncio
import itertools
import json
import logging
import re
import sqlite3
from urllib.parse import unquote

import httpx
import pytest

from app.config import Settings
from app.guard import Guard, PublicGate, RedactSecrets
from app.whatsapp.events import parse
from app.whatsapp.wati import WatiClient, WatiError

from .conftest import RATION_VALUES, mock_client, png_bytes

ENDPOINT = "https://live-mt-server.wati.io/api/ext/v3"  # as the WATI dashboard shows it
SECRET = "hook-secret-value"
SENDER = "919876543210"
TEXT_PATH = "/api/ext/v3/conversations/messages/text"
FILE_PATH = "/api/ext/v3/conversations/messages/file"


def accepted():
    return httpx.Response(200, json={"message": {"id": "sent-1", "owner": True}})


class FakeWati:
    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.messages: list[tuple[str, str]] = []
        self.files: list[bytes] = []
        self.media: dict[str, bytes] = {}  # message id -> file
        self.send_response = accepted
        self.file_response = accepted

    def __call__(self, request):
        self.requests.append(request)
        request.read()
        path = request.url.path
        if request.method == "POST" and path == TEXT_PATH:
            body = json.loads(request.content)
            self.messages.append((body["target"], body["text"]))
            return self.send_response()
        if request.method == "POST" and path == FILE_PATH:
            self.files.append(request.content)
            return self.file_response()
        if request.method == "GET" and path.startswith(FILE_PATH + "/"):
            content = self.media.get(unquote(path[len(FILE_PATH) + 1:]))
            if content is not None:
                return httpx.Response(200, content=content, headers={"content-type": "application/octet-stream"})
        return httpx.Response(400, json={"code": 400, "message": "Invalid request"})

    @property
    def downloads(self) -> list[str]:
        return [unquote(r.url.path[len(FILE_PATH) + 1:]) for r in self.requests if r.method == "GET"]

    @property
    def last(self) -> str:
        return self.messages[-1][1]


class Chat:
    def __init__(self, api, wati):
        self.api, self.wati = api, wati
        self._ids = itertools.count(1)

    def payload(self, text="", kind="text", media=None, sender=SENDER, message_id=None, **extra):
        number = next(self._ids)
        if media is not None:
            self.wati.media[f"wati-{number}"] = media
        return {
            "id": f"wati-{number}", "whatsappMessageId": message_id or f"wamid.{number}", "eventType": "message",
            "type": kind, "text": text, "data": None, "owner": False, "waId": sender, "statusString": "SENT",
            **extra,
        }

    def post(self, payload, secret=SECRET):
        return self.api.client.post("/whatsapp/webhook", params={"secret": secret}, json=payload)

    def send(self, text="", **kwargs) -> str:
        response = self.post(self.payload(text, **kwargs))
        assert response.status_code == 200, response.text
        return self.wati.last


@pytest.fixture
def chat(make_api, tmp_path):
    wati = FakeWati()
    settings = Settings(
        data_dir=tmp_path / "data", wati_api_endpoint=ENDPOINT, wati_api_token="test-token",
        wati_webhook_secret=SECRET,
    )
    api = make_api(settings, wati=WatiClient(ENDPOINT, "test-token", mock_client(wati)))
    return Chat(api, wati)


def application(chat, **fields):
    chat.api.create()
    chat.api.patch(mobile="9876543210", **fields)
    return chat.api.id


def test_health_and_unconfigured(api, chat):
    assert api.client.get("/health").json()["whatsapp"] == {"configured": False}
    assert chat.api.client.get("/health").json()["whatsapp"] == {"configured": True}
    assert api.client.post("/whatsapp/webhook", params={"secret": "x"}, json={}).status_code == 503


@pytest.mark.parametrize("secret", ["", "wrong", SECRET + "x", "गुप्त"])
def test_webhook_secret(chat, secret):
    response = chat.post(chat.payload("hi"), secret=secret)
    assert response.status_code == 401 and chat.wati.requests == []


@pytest.mark.parametrize(
    "changes",
    [{"owner": True}, {"eventType": "sentMessageDELIVERED"}, {"eventType": "sentMessageREAD_v2"},
     {"eventType": "sessionMessageSent", "owner": True}, {"eventType": "sessionMessageSent_v2", "owner": True},
     {"eventType": "sessionMessageFailed", "owner": None}, {"eventType": "newContactMessageReceived", "owner": None},
     {"eventType": "templateMessageSent"}, {"eventType": "message_bsuid", "waId": None}, {"waId": None},
     {"owner": None}],
)
def test_only_inbound_citizen_messages_are_handled(chat, changes):
    application(chat)
    response = chat.post({**chat.payload("hello"), **changes})
    assert response.json() == {"ok": True, "ignored": True} and chat.wati.requests == []


def test_text_is_a_conversation_turn_and_repeats_are_dropped(chat):
    application(chat)
    reply = chat.send("My name is Ravi Kumar", message_id="wamid.same")
    assert "born" in reply
    request = chat.wati.requests[-1]
    assert request.method == "POST" and str(request.url) == f"{ENDPOINT}/conversations/messages/text"
    assert request.headers["authorization"] == "Bearer test-token"
    assert json.loads(request.content) == {"target": SENDER, "text": reply}
    assert chat.api.get()["fields"]["full_name"] == {**chat.api.get()["fields"]["full_name"], "value": "Ravi Kumar", "source": "text"}

    again = chat.post(chat.payload("My name is Someone Else", message_id="wamid.same"))
    assert again.json() == {"ok": True, "duplicate": True} and len(chat.wati.messages) == 1


def test_no_match_asks_for_the_application_id_then_links(chat):
    chat.api.create()  # no mobile yet
    assert "application ID" in chat.send("My name is Ravi")  # three languages when the language is unknown
    assert chat.api.get()["fields"]["full_name"]["value"] is None
    reply = chat.send(f"it is {chat.api.id.upper().replace('JS-', 'js-')}")
    assert reply.startswith("Application found.") and "full name" in reply
    chat.send("My name is Ravi")
    assert chat.api.get()["fields"]["full_name"]["value"] == "Ravi"


def test_several_active_applications_are_never_guessed(chat):
    first = application(chat)
    second = application(chat)
    assert "application ID" in chat.send("My name is Ravi")
    for application_id in (first, second):
        chat.api.id = application_id
        assert chat.api.get()["fields"]["full_name"]["value"] is None
    chat.send(first)
    chat.send("My name is Ravi")
    chat.api.id = first
    assert chat.api.get()["fields"]["full_name"]["value"] == "Ravi"


def test_another_numbers_application_id_is_refused(chat):
    application_id = application(chat)
    refused = chat.send(application_id, sender="919000000001")
    unknown = chat.send("JS-0000000000000000", sender="919000000001")
    assert refused == unknown and "could not use" in refused
    assert "application ID" in chat.send("hello", sender="919000000001")


def test_yes_confirms_only_after_this_sender_was_read_the_details(chat):
    application(chat, **{k: v for k, v in RATION_VALUES.items() if k != "mobile"})
    chat.api.sample("residence_matching")
    chat.api.sample("photograph_sample")
    first = chat.send("yes")  # the read-back happened on the website, not on this phone
    assert "Let me read it back to you." in first
    assert chat.api.get()["stage"] == "review"
    assert "confirmed" in chat.send("yes")
    assert chat.api.get()["stage"] == "confirmed"


def test_a_reply_that_was_not_delivered_does_not_count_as_heard(chat):
    application(chat, **{k: v for k, v in RATION_VALUES.items() if k != "mobile"})
    chat.api.sample("residence_matching")
    chat.api.sample("photograph_sample")
    chat.wati.send_response = lambda: httpx.Response(400, json={"code": 400, "message": "Ticket expired"})
    chat.send("hello")
    chat.wati.send_response = accepted
    chat.send("yes")
    assert chat.api.get()["stage"] == "review"


def test_image_with_a_caption_is_stored_as_that_document(chat):
    application(chat)
    reply = chat.send("my photo", kind="image", media=png_bytes())
    assert reply.startswith("Received: Photograph.")
    document = chat.api.get()["documents"][0]
    assert (document["document_type"], document["channel"], document["filename"]) == ("photograph", "whatsapp", "whatsapp.png")
    download = chat.wati.requests[0]
    assert download.method == "GET" and str(download.url) == f"{ENDPOINT}/conversations/messages/file/wati-1"
    assert download.headers["authorization"] == "Bearer test-token"
    assert chat.wati.downloads == ["wati-1"]


def test_unsure_image_is_asked_about(chat):
    application(chat)
    assert "proof of residence or your photograph" in chat.send(kind="image", media=png_bytes())
    assert chat.api.get()["documents"] == []
    assert "Reply 1" in chat.send("hmm")
    assert chat.send("2").startswith("Received: Photograph.")
    assert chat.api.get()["documents"][0]["document_type"] == "photograph"


class FakeReader:
    def __init__(self, kind):
        self.kind = kind

    def classify(self, jpeg):
        return self.kind

    def read_residence(self, jpeg):
        return {"address": "Pune", "pincode": "411001"}


def test_vision_classifies_and_reads_a_residence_proof(chat):
    chat.api.container.whatsapp._reader = FakeReader("residence_proof")
    chat.api.container.reader = chat.api.container.whatsapp._reader
    application(chat)
    reply = chat.send(kind="image", media=png_bytes())
    assert reply.startswith("Received: Proof of residence.")
    state = chat.api.get()
    assert state["fields"]["address"]["value"] == "Pune" and state["documents"][0]["status"] == "processed"


def test_pdf_is_a_residence_proof_and_media_can_wait_for_the_id(chat):
    chat.api.create()
    assert "application ID" in chat.send(kind="document", media=b"%PDF-1.4 synthetic")
    assert chat.wati.messages and chat.wati.downloads == []
    reply = chat.send(chat.api.id)
    assert reply.startswith("Received: Proof of residence.")
    assert chat.api.get()["documents"][0]["mime_type"] == "application/pdf"


def test_media_falls_back_to_the_whatsapp_message_id(chat):
    application(chat)
    chat.wati.media = {"wamid.abc=": png_bytes()}
    chat.post(chat.payload("photo", kind="image", message_id="wamid.abc="))
    assert chat.wati.downloads == ["wati-1", "wamid.abc="]
    assert chat.api.get()["documents"][0]["document_type"] == "photograph"


def test_the_data_field_of_a_webhook_is_never_fetched(chat):
    application(chat)
    chat.send("photo", kind="image", data="https://evil.example/steal")
    assert {r.url.host for r in chat.wati.requests} == {"live-mt-server.wati.io"}


@pytest.mark.parametrize("media", [None, b"MZ not an image"])
def test_unusable_media(chat, media):
    application(chat)
    assert "could not use that file" in chat.send("photo", kind="image", media=media)
    assert chat.api.get()["documents"] == []


def test_other_message_types(chat):
    application(chat)
    assert "text messages, photos and PDF files only" in chat.send(kind="audio")


def test_pending_jobs_and_state_persist_in_sqlite_and_content_is_wiped(chat):
    queue = chat.api.container.whatsapp.queue
    message = parse(chat.payload("my aadhaar is 2345 6789 0123"))
    assert message.text == "my aadhaar is [Aadhaar removed]"
    assert queue.add(message.message_id, message.wa_id, message.to_dict())
    assert queue.pending()[0][1]["text"] == message.text  # survives until handled
    application(chat)
    chat.api.container.whatsapp.run_pending()  # what startup does with leftovers
    assert chat.wati.messages and queue.pending() == []
    with sqlite3.connect(chat.api.data_dir / "whatsapp.db") as database:
        assert database.execute("select status, payload from jobs").fetchall() == [("done", "")]
        state = json.loads(database.execute("select state from senders").fetchone()[0])
    database.close()
    assert "prompted" in state
    assert not queue.add(message.message_id, message.wa_id, message.to_dict())


def test_awaiting_application_id_is_remembered(chat):
    chat.send("hello")
    assert chat.api.container.whatsapp.queue.sender(SENDER)["awaiting_application_id"] is True


def test_failed_jobs_are_retried_a_limited_number_of_times(chat, monkeypatch):
    processor = chat.api.container.whatsapp

    def explode(message):
        raise RuntimeError("My name is Secret Content")

    monkeypatch.setattr(processor, "_handle", explode)
    chat.post(chat.payload("hi"))
    processor.run_pending()
    assert len(processor.queue.pending()) == 1
    processor.run_pending()
    assert processor.queue.pending() == []


def test_logs_carry_no_content(chat, caplog):
    caplog.set_level(logging.DEBUG)
    application(chat)
    chat.wati.send_response = lambda: httpx.Response(500, json={"info": "x"})
    chat.send("My name is Zebedee Quixote")
    logged = "\n".join(record.getMessage() for record in caplog.records if record.name.startswith("janseva"))
    assert "Zebedee" not in logged and SECRET not in logged
    assert logging.getLogger("httpx").level == logging.WARNING  # request URLs carry message ids


def test_secret_is_removed_from_the_request_before_it_can_be_logged():
    seen = {}

    async def app(scope, receive, send):
        seen.update(scope)

    scope = {
        "type": "http", "path": "/whatsapp/webhook", "headers": [],
        "query_string": f"secret={SECRET}&x=1".encode(),
    }
    asyncio.run(Guard(app)(scope, None, None))
    assert scope["query_string"] == b"x=1"  # the server logs from this same dict
    assert seen["state"]["webhook_secret"] == SECRET


def test_access_log_filter():
    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1", "POST", f"/wrong/path?secret={SECRET}&a=1", "1.1", 404), None,
    )
    RedactSecrets().filter(record)
    assert SECRET not in record.getMessage() and "secret=[redacted]&a=1" in record.getMessage()
    assert any(isinstance(f, RedactSecrets) for f in logging.getLogger("uvicorn.access").filters)


# --- sending the PDF --------------------------------------------------------------------------

def confirmed_with_pdf(chat):
    application(chat, **{k: v for k, v in RATION_VALUES.items() if k != "mobile"})
    chat.api.sample("residence_matching")
    chat.api.sample("photograph_sample")
    chat.api.client.post(f"/application/{chat.api.id}/confirm").raise_for_status()
    chat.api.client.post(f"/application/{chat.api.id}/generate-pdf").raise_for_status()


def send_whatsapp(api):
    return api.client.post(f"/application/{api.id}/send-whatsapp")


def test_send_pdf(chat):
    confirmed_with_pdf(chat)
    response = send_whatsapp(chat.api)
    assert response.status_code == 200 and response.json()["status"] == "sent"
    body = chat.wati.files[0]
    assert f'name="target"\r\n\r\n{SENDER}\r\n'.encode() in body
    assert b'name="caption"' in body and b"not a certificate" in body
    assert b'name="file"' in body and b"%PDF-" in body and f"{chat.api.id}.pdf".encode() in body
    request = chat.wati.requests[-1]
    assert str(request.url) == f"{ENDPOINT}/conversations/messages/file"
    assert request.headers["content-type"].startswith("multipart/form-data")
    assert request.headers["authorization"] == "Bearer test-token"


def test_send_pdf_preconditions(chat, ready):
    application(chat)
    assert send_whatsapp(chat.api).status_code == 409
    ready.say("yes")
    ready.client.post(f"/application/{ready.id}/generate-pdf").raise_for_status()
    response = send_whatsapp(ready)  # this app instance has no WATI configuration
    assert response.status_code == 503 and isinstance(response.json()["detail"], str)


@pytest.mark.parametrize(
    "response",
    [
        lambda: httpx.Response(200, json={"message": {"owner": True, "failed_detail": "Ticket has been expired"}}),
        lambda: httpx.Response(200, json={"success": False, "error": "Ticket has been expired"}),
        lambda: httpx.Response(400, json={"code": 400, "message": "Ticket has been expired"}),
    ],
)
def test_send_pdf_passes_on_wati_errors(chat, response):
    confirmed_with_pdf(chat)
    chat.wati.file_response = response
    result = send_whatsapp(chat.api)
    assert result.status_code == 502
    detail = result.json()["detail"]
    assert "Ticket has been expired" in detail and "send any WhatsApp message" in detail
    assert "test-token" not in detail


@pytest.mark.parametrize(
    "response, reason",
    [
        (httpx.Response(200, text="<html>"), "did not accept"),
        (httpx.Response(200, json={"ok": True}), "did not accept"),  # no sent message
        (httpx.Response(401), "HTTP 401"),
        (httpx.Response(429, text="slow down"), "HTTP 429"),
    ],
)
def test_unreadable_wati_responses_are_failures(response, reason):
    client = WatiClient(ENDPOINT, "t", mock_client(lambda request: response))
    with pytest.raises(WatiError, match=reason):
        client.send_message(SENDER, "hi")


@pytest.mark.parametrize(
    "endpoint",
    [ENDPOINT, ENDPOINT + "/", "https://live-mt-server.wati.io", "https://live-mt-server.wati.io/",
     "https://live-mt-server.wati.io/12345"],
)
def test_endpoint_may_be_the_dashboard_base_url_or_the_bare_host(endpoint):
    seen = []
    client = WatiClient(endpoint, "wati_x", mock_client(lambda request: seen.append(str(request.url)) or accepted()))
    client.send_message(SENDER, "hi")
    assert seen == [f"{ENDPOINT}/conversations/messages/text"]


def test_a_message_id_cannot_change_the_download_route():
    seen = []

    def refuse(request):
        seen.append(request.url.raw_path)
        return httpx.Response(404)

    with pytest.raises(WatiError):
        WatiClient(ENDPOINT, "t", mock_client(refuse)).download_media("..", "", "a/../b?c")
    assert seen == [b"/api/ext/v3/conversations/messages/file/a%2F..%2Fb%3Fc"]


# --- public access through a tunnel -----------------------------------------------------------

PUBLIC = {"host": "abc123.tunnel.example"}


def test_a_public_host_reaches_nothing_but_the_webhook(chat):
    application_id = application(chat)
    client = chat.api.client
    routes = [
        (method.upper(), re.sub(r"\{[^}]+\}", application_id, path))  # every API route, including new ones
        for path, operations in client.app.openapi()["paths"].items()
        for method in operations
        if path != "/whatsapp/webhook"
    ]
    assert {"/health", "/applications", f"/application/{application_id}/pdf"} <= {path for _, path in routes}
    routes += [("GET", path) for path in ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")]
    routes += [("GET", "/"), ("GET", "/whatsapp/webhook"), ("PUT", "/whatsapp/webhook"),
               ("POST", "/whatsapp/webhook/"), ("POST", "/whatsapp/webhook%2F..%2Fhealth"),
               ("POST", "//whatsapp/webhook"), ("POST", "/WhatsApp/Webhook")]
    for method, path in routes:
        response = client.request(
            method, "http://127.0.0.1:8000" + path, headers=PUBLIC, params={"secret": SECRET}, follow_redirects=False
        )
        assert response.status_code == 404, (method, path, response.status_code)
    preflight = {**PUBLIC, "origin": "http://localhost:3000", "access-control-request-method": "GET"}
    assert client.options("/health", headers=preflight).status_code == 404
    assert chat.wati.requests == []


def test_the_webhook_works_from_a_public_host_and_still_needs_its_secret(chat, api):
    application(chat)

    def post(params):
        return chat.api.client.post("/whatsapp/webhook", params=params, headers=PUBLIC, json=chat.payload("hello"))

    assert post({}).status_code == 401
    assert post({"secret": "wrong"}).status_code == 401
    assert chat.wati.requests == []
    assert post({"secret": SECRET}).json() == {"ok": True}
    assert len(chat.wati.messages) == 1
    unconfigured = api.client.post("/whatsapp/webhook", params={"secret": SECRET}, headers=PUBLIC, json={})
    assert unconfigured.status_code == 503


@pytest.mark.parametrize("host", ["localhost", "localhost:8000", "LocalHost:8000", "127.0.0.1", "127.0.0.1:8000"])
def test_local_hosts_reach_the_app(api, host):
    assert api.client.get("/health", headers={"host": host}).status_code == 200


@pytest.mark.parametrize(
    "host",
    ["", "testserver", "localhost.example.com", "127.0.0.1.nip.io", "example.com@localhost", "localhost:8000.example.com",
     "localhost.", "localhost,example.com", "0.0.0.0:8000", "[::1]:8000", "192.168.1.10:8000"],
)
def test_other_hosts_are_not_local(api, host):
    assert api.client.get("/health", headers={"host": host}).status_code == 404


@pytest.mark.parametrize(
    "header", ["forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "cf-connecting-ip"]
)
def test_a_tunnel_that_rewrites_the_host_is_still_public(api, header):
    assert api.client.get("/health", headers={header: "203.0.113.7"}).status_code == 404


@pytest.mark.parametrize("headers", [[], [(b"host", b"localhost"), (b"host", b"example.com")]])
def test_missing_or_repeated_host_headers_are_not_local(headers):
    reached, sent = [], []

    async def app(scope, receive, send):
        reached.append(scope)

    async def send(message):
        sent.append(message)

    for scope in ({"type": "http", "method": "GET", "path": "/health"}, {"type": "websocket", "path": "/health"}):
        asyncio.run(PublicGate(app)({**scope, "headers": headers}, None, send))
    assert reached == [] and sent[0]["status"] == 404 and sent[-1]["type"] == "websocket.close"
