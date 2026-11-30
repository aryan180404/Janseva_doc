"""The Aadhaar number is removed, not masked, everywhere. All numbers here are made up."""
import pytest

from app.aadhaar import PLACEHOLDER, redact

NUMBER = "234567890123"


@pytest.mark.parametrize(
    "text",
    [
        "234567890123", "2345 6789 0123", "2345-6789-0123", "my aadhaar is 2345 6789 0123.",
        "२३४५ ६७८९ ०१२३", "आधार २३४५६७८९०१२३", "aadhaar_234567890123.pdf",
        "aadhaar number 2 3 4 5 6 7 8 9 0 1 2 3",
    ],
)
def test_numbers_are_removed(text):
    result = redact(text)
    assert PLACEHOLDER in result
    assert not any(part in result for part in ("2345", "0123", "२३४५", "०१२३", "X"))


@pytest.mark.parametrize(
    "text",
    [
        "+919876543210", "+91 98765 43210", "+91-98765-43210", "9876543210", "123456789012", "012345678901",
        "income 240000 pincode 411001", "1234567890123456", "98765 43210",
    ],
)
def test_other_numbers_are_kept(text):
    assert redact(text) == text


def test_never_stored_anywhere(api):
    api.create()
    api.say(f"my aadhaar is {NUMBER}", channel="text")
    api.say("My name is Ravi Kumar and my aadhaar is 2345 6789 0123", channel="text")
    api.patch(address="Pune, Aadhaar 2345-6789-0123")
    response = api.upload("residence_proof", f"aadhaar {NUMBER}.txt", f"Name: Ravi Kumar\nAadhaar: {NUMBER}\n".encode())
    assert response.status_code == 200
    document = response.json()["application"]["documents"][0]
    assert PLACEHOLDER in document["filename"]
    api.extract(document["id"])
    download = api.client.get(f"/documents/{document['id']}/file", params={"application_id": api.id})
    assert PLACEHOLDER in download.text

    application = api.get()
    assert PLACEHOLDER in application["fields"]["address"]["value"]
    assert any(PLACEHOLDER in turn["text"] for turn in application["conversation"])
    history = api.client.get(f"/application/{api.id}/history").text
    # search everything on disk: database and stored files
    stored = b"".join(p.read_bytes() for p in api.data_dir.rglob("*") if p.is_file())
    for form in (NUMBER, "2345 6789 0123", "2345-6789-0123", "XXXX"):
        assert form.encode() not in stored
        assert form not in history and form not in str(application)


def test_a_bare_number_is_not_stored_as_an_answer(api):
    api.create()
    result = api.say(NUMBER)
    assert result["extracted"] == [] and result["application"]["fields"]["full_name"]["value"] is None
