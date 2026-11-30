import json

import httpx

from app.english import English


def _english(reply):
    def handler(request):
        content = json.dumps(reply, ensure_ascii=False)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return English("k", "m", httpx.Client(transport=httpx.MockTransport(handler)))


def test_only_asked_for_english_text_is_kept():
    english = _english({"full_name": "Sunil Verma", "district": "पुणे", "other": "x"})
    assert english.spell({"full_name": "सुनील वर्मा", "district": "पुणे"}) == {"full_name": "Sunil Verma"}


def test_no_key_means_no_request():
    assert English("", "m").spell({"full_name": "सुनील"}) == {}


def test_spelling_is_shown_and_dropped_when_the_detail_changes(api):
    api.create("income_certificate", "hi")
    api.patch(full_name="सुनील वर्मा", mobile="9876543210")
    container = api.client.app.state.container
    container.english = _english({"full_name": "Sunil Verma"})
    assert api.client.post(f"/application/{api.id}/english").json() == {"full_name": "Sunil Verma"}
    assert api.get()["fields"]["full_name"]["english"] == "Sunil Verma"
    api.patch(full_name="सुनीता वर्मा")
    assert api.get()["fields"]["full_name"]["english"] is None


def test_form_names_are_english_in_every_language(api):
    for service in api.client.get("/services").json():
        assert len(set(service["name"].values())) == 1