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