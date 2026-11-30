import pytest

from app.config import Settings

HOST = {"host": "example-janseva.vercel.app", "x-forwarded-for": "203.0.113.9"}
TUNNEL = {"host": "localhost", "x-forwarded-for": "203.0.113.9"}
PRIVATE = ["/applications", "/applications/", "/docs", "/openapi.json", "/redoc"]


@pytest.fixture
def public(make_api, tmp_path):
    return make_api(Settings(data_dir=tmp_path / "d", public=True)).client


@pytest.mark.parametrize("prefix", ["", "/api"])
def test_a_public_host_is_open_to_everyone(public, prefix):
    assert public.get(prefix + "/health", headers=HOST).status_code == 200
    assert public.get(prefix + "/services", headers=HOST).status_code == 200
    assert public.get("/apiservices", headers=HOST).status_code == 404


@pytest.mark.parametrize("prefix", ["", "/api"])
@pytest.mark.parametrize("path", PRIVATE)
def test_listings_stay_private(public, prefix, path):
    assert public.get(prefix + path, headers=HOST).status_code == 404


@pytest.mark.parametrize("headers", [HOST, TUNNEL])
@pytest.mark.parametrize("path", ["/services", "/api/services", "/health"])
def test_otherwise_nothing_is_public(make_api, tmp_path, headers, path):
    client = make_api(Settings(data_dir=tmp_path / "d")).client
    assert client.get(path, headers=headers).status_code == 404


def test_upload_limit_applies_under_the_prefix(public):
    big = b"x" * (300 * 1024)  # over the default limit, under the upload limit
    assert public.post("/api/ai/next-question", content=big, headers=HOST).status_code == 413
    assert public.post("/api/documents/upload", content=big, headers=HOST).status_code == 422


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
    assert settings.serverless and settings.public and settings.data_dir.parts[-2:] == ("tmp", "janseva")
    monkeypatch.delenv("VERCEL")
    monkeypatch.delenv("PUBLIC_API", raising=False)
    local = load_settings(tmp_path / "none.env")
    assert not local.serverless and not local.public
