import pytest

from app.config import Settings

CODE = "a-long-demo-code-123"
WEB = "https://example-janseva.vercel.app"
HOST = {"host": "example-api.onrender.com"}


@pytest.fixture
def public(make_api, tmp_path):
    return make_api(Settings(data_dir=tmp_path / "d", access_code=CODE, web_origins=(WEB,))).client


def test_public_visitors_need_the_code(public):
    assert public.get("/services", headers=HOST).status_code == 401
    assert public.get("/services", headers={**HOST, "x-access-code": "wrong"}).status_code == 401
    assert public.get("/services", headers={**HOST, "x-access-code": CODE}).status_code == 200


def test_the_site_can_read_the_refusal_and_ask_for_the_code(public):
    refused = public.get("/services", headers={**HOST, "origin": WEB})
    assert refused.headers["access-control-allow-origin"] == WEB
    other = public.get("/services", headers={**HOST, "origin": "https://elsewhere.example"})
    assert "access-control-allow-origin" not in other.headers


def test_preflight_and_health_are_open(public):
    asked = {**HOST, "origin": WEB, "access-control-request-method": "POST", "access-control-request-headers": "x-access-code"}
    assert public.options("/application/create", headers=asked).status_code == 200
    assert public.get("/health", headers=HOST).status_code == 200


@pytest.mark.parametrize("path", ["/applications", "/applications/", "/docs", "/openapi.json", "/redoc"])
def test_listings_stay_private_even_with_the_code(public, path):
    assert public.get(path, headers={**HOST, "x-access-code": CODE}).status_code == 404


@pytest.mark.parametrize("code", ["", "short"])
def test_without_a_long_code_nothing_is_public(make_api, tmp_path, code):
    client = make_api(Settings(data_dir=tmp_path / "d", access_code=code)).client
    assert client.get("/services", headers={**HOST, "x-access-code": code}).status_code == 404

FORWARDED = {**HOST, "x-forwarded-for": "203.0.113.9"}


@pytest.mark.parametrize("path", ["/applications", "/applications/", "/docs", "/openapi.json", "/redoc"])
def test_the_api_prefix_does_not_open_private_listings(public, path):
    assert public.get("/api" + path, headers={**FORWARDED, "x-access-code": CODE}).status_code == 404


def test_the_api_prefix_is_the_same_service(public):
    assert public.get("/api/health", headers=FORWARDED).status_code == 200
    assert public.get("/api/services", headers=FORWARDED).status_code == 401
    coded = {**FORWARDED, "x-access-code": CODE}
    assert public.get("/api/services", headers=coded).json() == public.get("/services", headers=coded).json()
    assert public.get("/apiservices", headers=coded).status_code == 404


def test_upload_limit_and_webhook_rules_apply_under_the_prefix(public):
    coded = {**FORWARDED, "x-access-code": CODE}
    big = b"x" * (300 * 1024)  # over the default limit, under the upload limit
    assert public.post("/api/ai/next-question", content=big, headers=coded).status_code == 413
    assert public.post("/api/documents/upload", content=big, headers=coded).status_code == 422


def test_a_serverless_host_needs_supabase_and_never_caches(tmp_path):
    from app.stores import StoreError, build_store
    from app.workspace import Workspace

    with pytest.raises(StoreError):
        build_store(Settings(data_dir=tmp_path, serverless=True))

    class Remote:
        name = "supabase"

    remote = Remote()
    assert Workspace(lambda: remote, cache=False).store is remote
    assert Workspace(lambda: remote).store is not remote


def test_vercel_is_recognised(monkeypatch, tmp_path):
    from app.config import load_settings

    monkeypatch.setenv("VERCEL", "1")
    settings = load_settings(tmp_path / "none.env")
    assert settings.serverless and settings.data_dir.parts[-2:] == ("tmp", "janseva")
    monkeypatch.delenv("VERCEL")
    assert not load_settings(tmp_path / "none.env").serverless
