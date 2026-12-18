"""The Supabase store against an in-memory fake of the PostgREST and Storage REST APIs."""
import json
import re
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.stores import StoreError, SupabaseStore, build_store, storage_name
from app.stores.base import DOCUMENT_COLUMNS, HISTORY_COLUMNS
from app.stores.supabase import auth_headers

from .conftest import RATION_VALUES, mock_client, png_bytes

URL = "https://example-project.supabase.co"
MIGRATION = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "0001_init.sql"


class FakeSupabase:
    def __init__(self):
        self.tables = {"applications": [], "documents": [], "field_history": []}
        self.objects: dict[str, bytes] = {}
        self.requests: list[httpx.Request] = []
        self.fail: dict[tuple[str, str], int] = {}  # (method, path prefix) -> status

    @staticmethod
    def _value(row, column):
        if "->" in column:  # state->fields->mobile->>value
            node = row
            for part in re.split("->>?", column):
                node = (node or {}).get(part)
            return node
        return row.get(column)

    def _matching(self, table, params):
        rows = self.tables[table]
        for column, condition in params.items():
            if column in ("select", "order", "limit"):
                continue
            operator, _, expected = condition.partition(".")
            allowed = expected.strip("()").split(",") if operator == "in" else [expected]
            rows = [r for r in rows if str(self._value(r, column)) in allowed]
        return rows

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path, method = request.url.path, request.method
        for (fail_method, prefix), status in self.fail.items():
            if method == fail_method and path.startswith(prefix):
                return httpx.Response(status, json={"message": "secret row data"})
        params = dict(request.url.params)
        if path.startswith("/storage/v1/object/"):
            key = path.removeprefix("/storage/v1/object/").removeprefix("authenticated/")
            if method == "POST":
                if key in self.objects and request.headers["x-upsert"] != "true":
                    return httpx.Response(400, json={"statusCode": "409", "error": "Duplicate"})
                self.objects[key] = request.read()
                return httpx.Response(200, json={"Key": key})
            if key not in self.objects:
                return httpx.Response(400, json={"statusCode": "404", "error": "not_found"})
            if method == "DELETE":
                del self.objects[key]
                return httpx.Response(200, json={})
            return httpx.Response(200, content=self.objects[key])

        table = path.removeprefix("/rest/v1/")
        if method == "POST":
            body = json.loads(request.content)
            self.tables[table].extend(body if isinstance(body, list) else [body])
            return httpx.Response(201)
        rows = self._matching(table, params)
        if method == "PATCH":
            for row in rows:
                row.update(json.loads(request.content))
            return httpx.Response(200, json=rows)
        if method == "DELETE":
            self.tables[table] = [r for r in self.tables[table] if r not in rows]
            return httpx.Response(204)
        if params.get("order", "").startswith("created_at.desc"):
            rows = sorted(rows, key=lambda r: r["created_at"], reverse=True)
        if params.get("select", "*") != "*":
            rows = [{c: r.get(c) for c in params["select"].split(",")} for r in rows]
        return httpx.Response(200, content=json.dumps(rows))


def make_store(fake, key="sb_secret_test"):
    return SupabaseStore(URL, key, mock_client(fake))


def test_header_rules_for_new_and_legacy_keys():
    assert auth_headers("sb_secret_abc") == {"apikey": "sb_secret_abc"}
    assert auth_headers("eyJhbGc.x.y") == {"apikey": "eyJhbGc.x.y", "Authorization": "Bearer eyJhbGc.x.y"}
    with pytest.raises(StoreError):
        auth_headers("sb_publishable_abc")


@pytest.mark.parametrize("key,bearer", [("sb_secret_test", None), ("eyJ.legacy.jwt", "Bearer eyJ.legacy.jwt")])
def test_headers_on_every_request(key, bearer):
    fake = FakeSupabase()
    store = make_store(fake, key)
    store.list_applications()
    store.save_pdf("JS-0000000000000000", b"%PDF-1")
    for request in fake.requests:
        assert request.headers["apikey"] == key and request.headers.get("authorization") == bearer
        assert "mozilla" not in request.headers["user-agent"].lower()  # secret keys are refused for browsers


def test_whole_application_flow_through_supabase(make_api, tmp_path):
    fake = FakeSupabase()
    api = make_api(Settings(data_dir=tmp_path / "data"), store=make_store(fake))
    assert api.client.get("/health").json()["storage"] == "supabase"
    api.create()
    api.patch(**RATION_VALUES)
    photo = api.upload("photograph", "me photo.png", png_bytes()).json()
    api.sample("residence_matching")
    assert api.say("yes")["application"]["stage"] == "confirmed"
    api.client.post(f"/application/{api.id}/generate-pdf").raise_for_status()
    assert api.client.get(f"/application/{api.id}/pdf").content.startswith(b"%PDF-")

    key = f"citizen-documents/{api.id}/{photo['document_id']}_me_photo.png"
    assert fake.objects[key] == png_bytes()
    row = next(r for r in fake.tables["documents"] if r["id"] == photo["document_id"])
    assert set(row) == set(DOCUMENT_COLUMNS) and row["storage_path"] == key.removeprefix("citizen-documents/")
    assert set(fake.tables["field_history"][0]) == {*HISTORY_COLUMNS, "application_id"}
    assert set(fake.tables["applications"][0]) == {
        "id", "service_id", "language", "status", "state", "created_at", "updated_at",
    }
    listed = api.client.get("/applications").json()[0]
    assert listed["document_count"] == 2 and listed["applicant_name"] == "Aryan Sharma"
    assert api.client.get(f"/application/{api.id}/history").json()[0]["field_id"] == "full_name"
    assert [r["id"] for r in api.container.workspace.store.find_by_mobile("9876543210")] == [api.id]

    download = api.client.get(f"/documents/{photo['document_id']}/file", params={"application_id": api.id})
    assert download.content == png_bytes()
    assert any(r.url.path.startswith("/storage/v1/object/authenticated/citizen-documents/") for r in fake.requests)
    api.delete(photo["document_id"])
    assert key not in fake.objects and len(fake.tables["documents"]) == 1
    assert f"citizen-documents/{api.id}/generated/application.pdf" not in fake.objects  # stale copy removed
    assert not (tmp_path / "data").exists()  # nothing was written locally


def test_failures_are_errors_and_never_fall_back_to_local(make_api, tmp_path):
    fake = FakeSupabase()
    api = make_api(Settings(data_dir=tmp_path / "data"), store=make_store(fake))
    fake.fail[("POST", "/rest/v1/applications")] = 401
    response = api.client.post("/application/create", json={"service_id": "ration_card", "language": "en", "consent": True})
    assert response.status_code == 502
    assert "401" in response.json()["detail"] and "secret row data" not in response.text
    assert not (tmp_path / "data").exists()


def test_network_failure(make_api, tmp_path):
    def down(request):
        raise httpx.ConnectError("no route", request=request)

    api = make_api(Settings(data_dir=tmp_path / "data"), store=SupabaseStore(URL, "sb_secret_x", mock_client(down)))
    response = api.client.get("/applications")
    assert response.status_code == 502 and "could not connect" in response.json()["detail"]


def test_failed_metadata_insert_removes_the_uploaded_file(make_api, tmp_path):
    fake = FakeSupabase()
    api = make_api(Settings(data_dir=tmp_path / "data"), store=make_store(fake))
    api.create()
    fake.fail[("POST", "/rest/v1/documents")] = 500
    assert api.upload("photograph", "a.png", png_bytes()).status_code == 502
    assert fake.objects == {}


def test_misconfigured_key_is_reported_per_request(make_api, tmp_path):
    settings = Settings(data_dir=tmp_path / "data", supabase_url=URL, supabase_secret_key="sb_publishable_x")
    api = make_api(settings)
    response = api.client.get("/applications")
    assert response.status_code == 502 and "secret key is required" in response.json()["detail"]


def test_store_selection(tmp_path):
    assert storage_name(Settings()) == "local"
    assert storage_name(Settings(supabase_url=URL)) == "local"  # a key is needed too
    legacy = Settings(supabase_url=URL, supabase_service_role_key="eyJ.a.b", data_dir=tmp_path)
    assert storage_name(legacy) == "supabase" and build_store(legacy).name == "supabase"


def test_find_by_mobile_refuses_filter_injection():
    fake = FakeSupabase()
    assert make_store(fake).find_by_mobile("1,2") == [] and fake.requests == []


def test_migration_matches_the_store():
    sql = MIGRATION.read_text(encoding="utf-8")
    for table, columns in (("documents", DOCUMENT_COLUMNS), ("field_history", HISTORY_COLUMNS)):
        block = sql.split(f"create table if not exists public.{table}")[1].split(");")[0]
        for column in columns:
            assert re.search(rf"^\s+{column}\s", block, re.MULTILINE), column
        assert f"alter table public.{table} enable row level security" in sql
        assert f"grant select, insert, update, delete on public.{table} to service_role" in sql
    assert "create policy" not in sql.lower()
    assert "'citizen-documents',\n  false" in sql


@pytest.mark.parametrize(
    "error, words",
    [
        (httpx.ConnectError("[Errno -2] Name or service not known"), "host in SUPABASE_URL was not found"),
        (httpx.ConnectTimeout("timed out"), "timed out"),
        (httpx.UnsupportedProtocol("missing scheme"), "not a valid address"),
    ],
)
def test_network_failures_say_why(make_api, tmp_path, error, words):
    def down(request):
        error.request = request
        raise error

    api = make_api(Settings(data_dir=tmp_path / "data"), store=SupabaseStore(URL, "sb_secret_x", mock_client(down)))
    response = api.client.get("/applications")
    assert response.status_code == 502 and words in response.json()["detail"]
    health = api.client.get("/health", params={"check": "storage"}).json()
    assert health["ok"] is False and words in health["storage_check"]["error"]


def test_health_storage_check_passes(make_api, tmp_path):
    api = make_api(Settings(data_dir=tmp_path / "data"), store=make_store(FakeSupabase()))
    assert api.client.get("/health", params={"check": "storage"}).json()["storage_check"] == {"ok": True}
    assert "storage_check" not in api.client.get("/health").json()


@pytest.mark.parametrize(
    "raw",
    [
        "https://abc.supabase.co",
        "abc.supabase.co",
        '"https://abc.supabase.co/"',
        "https://abc.supabase.co/rest/v1/",
        "SUPABASE_URL=https://abc.supabase.co",
    ],
)
def test_supabase_url_forms(tmp_path, monkeypatch, raw):
    from app.config import load_settings

    monkeypatch.setenv("SUPABASE_URL", raw)
    assert load_settings(tmp_path / "none.env").supabase_url == "https://abc.supabase.co"
