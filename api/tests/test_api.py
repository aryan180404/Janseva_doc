"""Endpoints, error shapes and the on-screen actions."""
import logging

import pytest

from app.config import Settings
from app.stores.local import LocalStore

from .conftest import RATION_VALUES, png_bytes


def detail(response, status):
    assert response.status_code == status, response.text
    assert isinstance(response.json()["detail"], str) and response.json()["detail"]
    return response.json()["detail"]


def test_health_services_samples(api):
    assert api.client.get("/health").json() == {
        "ok": True, "storage": "local", "llm": {"provider": "rules", "model": None},
        "vision": {"model": None},
        "whatsapp": {"configured": False},
    }
    assert [s["id"] for s in api.client.get("/services").json()] == [
        "income_certificate", "domicile_certificate", "ration_card",
    ]
    samples = api.client.get("/samples").json()
    assert [s["id"] for s in samples] == ["residence_matching", "residence_old_address", "photograph_sample"]
    assert all(set(s) == {"id", "document_type", "label"} and isinstance(s["label"], str) for s in samples)


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:3000"])
def test_cors(api, origin):
    for method in ("GET", "POST", "PATCH", "DELETE"):
        response = api.client.options(
            "/application/create",
            headers={"Origin": origin, "Access-Control-Request-Method": method, "Access-Control-Request-Headers": "content-type"},
        )
        assert response.headers["access-control-allow-origin"] == origin
    other = api.client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_error_shapes(api):
    create = lambda **body: api.client.post("/application/create", json=body)  # noqa: E731
    for consent in ({}, {"consent": False}, {"consent": "true"}, {"consent": 1}):
        detail(create(service_id="ration_card", language="en", **consent), 400)
    detail(create(service_id="passport", language="en", consent=True), 400)
    assert "language" in detail(create(service_id="ration_card", language="ta", consent=True), 422)
    assert "service_id" in detail(create(language="en"), 422)
    detail(api.client.post("/application/create", content=b"{not json", headers={"content-type": "application/json"}), 422)
    detail(api.client.post("/documents/upload", data={}), 422)
    detail(api.client.get("/application/JS-0000000000000000"), 404)
    detail(api.client.get("/application/..%2F..%2Fetc"), 404)
    detail(api.client.get("/nowhere"), 404)
    detail(api.client.post("/application/validate", json={"application_id": "nope"}), 404)

    api.create()
    secret = "Zebedee Quixote " * 300
    message = detail(api.client.post("/ai/next-question", json={"application_id": api.id, "text": secret, "channel": "text"}), 400)
    assert "Zebedee" not in message
    bad = api.client.post("/ai/next-question", json={"application_id": api.id, "text": "x", "channel": "Zebedee"})
    assert "Zebedee" not in detail(bad, 422)  # submitted values are not echoed
    detail(api.client.patch(f"/application/{api.id}/fields", json={"fields": {"guardian_name": "x"}}), 400)
    detail(api.client.patch(f"/application/{api.id}/fields", json={"fields": {}}), 400)
    detail(api.client.patch(f"/application/{api.id}/fields", json={"fields": {"address": "x" * 1001}}), 400)
    detail(api.client.post("/documents/sample", json={"application_id": api.id, "sample_id": "nope"}), 404)
    detail(api.client.post("/documents/extract", json={"application_id": api.id, "document_id": "DOC-0000000000000000"}), 404)
    detail(api.client.delete("/documents/DOC-0000000000000000", params={"application_id": api.id}), 404)
    detail(api.client.post(f"/application/{api.id}/confirm"), 409)
    detail(api.client.post(f"/application/{api.id}/generate-pdf"), 409)
    detail(api.client.get(f"/application/{api.id}/pdf"), 404)
    big = api.client.post("/ai/next-question", content=b"x" * 400_000, headers={"content-type": "application/json"})
    detail(big, 413)


def test_crash_returns_json_without_leaking_content(api, caplog, monkeypatch):
    api.create()

    def explode(*_):
        raise RuntimeError("Zebedee Quixote lives here")

    monkeypatch.setattr(api.container.workspace, "load", explode)
    response = api.client.get(f"/application/{api.id}", headers={"Origin": "http://localhost:3000"})
    assert detail(response, 500) == "Internal server error"
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    with caplog.at_level(logging.ERROR):
        api.client.get(f"/application/{api.id}")
    assert "RuntimeError" in caplog.text
    assert "Zebedee" not in "".join(r.getMessage() for r in caplog.records if r.name == "janseva")


def test_application_shape(api):
    application = api.create("income_certificate", "mr")
    assert application["id"].startswith("JS-") and len(application["id"]) == 19
    assert set(application) == {
        "id", "service_id", "language", "status", "stage", "fields", "documents", "conversation",
        "pending_field_id", "validation", "pdf_ready", "consent", "created_at", "updated_at",
    }
    assert set(application["fields"]["full_name"]) == {
        "value", "status", "source", "confidence", "previous_value", "proposed", "evidence", "english", "updated_at",
    }
    assert application["status"] == "collecting" and application["conversation"][0]["role"] == "assistant"
    assert api.client.get(f"/application/{api.id}").json() == application
    validation = api.client.post("/application/validate", json={"application_id": api.id}).json()
    assert validation == application["validation"]


def test_list_is_newest_first(api):
    first = api.create() and api.id
    second = api.create("domicile_certificate") and api.id
    api.patch(full_name="Ravi Kumar")
    api.sample("photograph_sample")
    listed = api.client.get("/applications").json()
    assert [a["id"] for a in listed] == [second, first]
    assert listed[0]["applicant_name"] == "Ravi Kumar" and listed[0]["document_count"] == 1
    assert listed[1]["applicant_name"] is None
    assert set(listed[0]) == {
        "id", "service_id", "language", "status", "applicant_name", "document_count", "created_at", "updated_at",
    }


def test_manual_edit_stores_canonical_and_flags_invalid(api):
    api.create()
    application = api.patch(date_of_birth="15 Aug 1998", mobile="+91 98765 43210", pincode="abc")
    fields = application["fields"]
    assert fields["date_of_birth"]["value"] == "1998-08-15" and fields["mobile"]["value"] == "9876543210"
    assert fields["pincode"]["value"] == "abc"
    assert [e["field_id"] for e in application["validation"]["errors"]] == ["pincode"]
    detail(api.client.post(f"/application/{api.id}/fields/pincode/confirm"), 409)
    cleared = api.patch(pincode="")["fields"]["pincode"]
    assert cleared["status"] == "missing" and cleared["value"] is None


def conflicted(api):
    api.create()
    api.patch(**{**RATION_VALUES, "address": "Nagpur"})
    return api.sample("residence_matching")


def test_resolve_and_confirm_endpoints(api):
    conflicted(api)
    url = f"/application/{api.id}/fields/address"
    detail(api.client.post(f"{url}/confirm"), 409)
    detail(api.client.post(f"{url}/resolve", json={"choice": "custom"}), 400)
    detail(api.client.post(f"{url}/resolve", json={"choice": "custom", "value": "  "}), 400)
    detail(api.client.post(f"{url}/resolve", json={"choice": "other"}), 422)
    detail(api.client.post(f"/application/{api.id}/fields/pincode/resolve", json={"choice": "current"}), 409)
    detail(api.client.post(f"/application/{api.id}/fields/nope/resolve", json={"choice": "current"}), 404)
    detail(api.client.post(f"/application/{api.id}/fields/pincode/resolve", json={"choice": "custom", "value": "1"}), 409)

    resolved = api.client.post(f"{url}/resolve", json={"choice": "current", "note": "I moved"}).json()
    assert resolved["fields"]["address"]["status"] == "confirmed"
    assert resolved["validation"]["warnings"][0]["field_id"] == "address"
    assert resolved["conversation"][-1]["text"].startswith("We're nearly done. I just need your Photograph")
    record = api.container.workspace.store.get_application(api.id)
    assert record["state"]["clarifications"][0]["note"] == "I moved"

    confirmed = api.client.post(f"/application/{api.id}/fields/mobile/confirm").json()
    assert confirmed["fields"]["mobile"]["status"] == "confirmed"
    history = api.client.get(f"/application/{api.id}/history").json()
    assert [row["action"] for row in history][-2:] == ["resolve_current", "confirm"]


def test_confirm_endpoint(ready):
    confirmed = ready.client.post(f"/application/{ready.id}/confirm").json()
    assert confirmed["status"] == confirmed["stage"] == "confirmed"
    assert confirmed["conversation"][-1]["text"].startswith("Your application is confirmed")
    submitted = ready.client.post(f"/application/{ready.id}/submit").json()
    assert submitted["status"] == "manual_submission_required" and "NOT been submitted" in submitted["message"]
    assert ready.get()["status"] == "confirmed"


def test_delete_document(ready):
    document = ready.get()["documents"][0]
    stored = list(ready.data_dir.rglob(f"{document['id']}_*"))
    assert len(stored) == 1
    ready.say("yes")
    application = ready.delete(document["id"])
    assert application["status"] == "collecting" and application["stage"] == "documents"
    assert [d["document_type"] for d in application["documents"]] == ["photograph"]
    assert not stored[0].exists()
    for field in application["fields"].values():
        assert all(e["document_id"] != document["id"] for e in field["evidence"])
    assert application["fields"]["address"]["value"] == "Pune"  # typed by the citizen first


def test_delete_clears_values_that_only_the_document_gave(api):
    api.create()
    added = api.sample("residence_matching")
    assert added["extracted"] == ["full_name", "date_of_birth", "address", "pincode"]
    assert added["application"]["fields"]["address"]["status"] == "ocr_extracted"
    api.client.post(f"/application/{api.id}/fields/full_name/confirm").raise_for_status()
    application = api.delete(added["document_id"])
    assert application["fields"]["address"]["status"] == "missing"
    assert application["fields"]["full_name"]["value"] == "Aryan Sharma"  # confirmed by the citizen
    assert application["pending_field_id"] == "date_of_birth"


def test_samples_and_extract_are_idempotent(api):
    api.create()
    first = api.sample("residence_matching")
    again = api.sample("residence_matching")
    assert again["document_id"] == first["document_id"] and len(again["application"]["documents"]) == 1
    assert again["application"]["fields"] == first["application"]["fields"]
    extracted = api.extract(first["document_id"])
    assert extracted["application"]["fields"] == first["application"]["fields"]
    assert extracted["application"]["conversation"] == first["application"]["conversation"]
    photo = api.sample("photograph_sample")
    assert photo["extracted"] == [] and photo["application"]["documents"][1]["status"] == "received"


def test_text_document_with_nothing_readable(api):
    api.create()
    uploaded = api.upload("residence_proof", "note.txt", b"hello there").json()
    assert uploaded["application"]["documents"][0]["status"] == "received"
    result = api.extract(uploaded["document_id"])
    assert result["extracted"] == [] and result["application"]["documents"][0]["status"] == "needs_review"


def test_local_store_handles_very_long_paths(tmp_path):
    deep = tmp_path
    while len(str(deep)) < 280:
        deep = deep / ("d" * 40)
    store = LocalStore.__new__(LocalStore)
    store.root = deep
    store.files = deep / "files"
    store._write("JS-1/DOC-1_a.png", png_bytes())
    assert store.read_file("JS-1/DOC-1_a.png") == png_bytes()
    store._remove("JS-1/DOC-1_a.png")


def test_data_survives_a_restart(make_api, tmp_path):
    settings = Settings(data_dir=tmp_path / "data")
    first = make_api(settings)
    first.create()
    first.patch(full_name="Ravi")
    second = make_api(settings)
    second.id = first.id
    assert second.get()["fields"]["full_name"]["value"] == "Ravi"
