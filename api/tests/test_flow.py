"""The conversation stages: a whole ration card application by voice, and the safety rules."""
import io

import pytest
from pypdf import PdfReader

from .conftest import RATION_VALUES


def test_voice_only_ration_card_to_pdf(api):
    created = api.create("ration_card", "en")
    assert created["stage"] == "collecting" and created["pending_field_id"] == "full_name"
    assert created["conversation"][-1]["text"] == "Let's start with the head of your family. What's their full name?"
    assert created["consent"]["version"] == "v0-draft" and created["consent"]["language"] == "en"

    for answer, field in [
        ("My name is Aryan Sharma", "full_name"),
        ("15 August 1998", "date_of_birth"),
        ("I live in Nagpur", "address"),
        ("four four zero is not it, 440001", "pincode"),
        ("9876543210", "mobile"),
        ("two point four, I mean 2.4 lakh", "annual_family_income"),
        ("three", "family_members_count"),
        ("Aryan, Sita and Ram", "family_member_names"),
    ]:
        result = api.say(answer)
        assert result["extracted"] == [field], answer
        assert result["end_call"] is False and result["engine"] == "rules"

    assert result["application"]["stage"] == "documents"
    assert "Proof of residence" in result["reply"]
    assert result["application"]["pending_field_id"] is None

    # a document arrives and disagrees: the new question is appended by the backend
    uploaded = api.sample("residence_old_address")
    application = uploaded["application"]
    assert application["stage"] == "resolving" and application["pending_field_id"] == "address"
    last = application["conversation"][-1]
    assert last["role"] == "assistant" and "you told me Nagpur, but your document says Nashik" in last["text"]

    resolved = api.say("the second one")
    assert resolved["application"]["fields"]["address"] == {
        **resolved["application"]["fields"]["address"], "value": "Nashik", "status": "confirmed", "proposed": None,
    }
    assert resolved["application"]["stage"] == "resolving"  # the PIN code differs too
    resolved = api.say("422001")  # same as the proposed value, said aloud
    assert resolved["application"]["fields"]["pincode"]["value"] == "422001"
    assert resolved["application"]["stage"] == "documents" and "Photograph" in resolved["reply"]

    application = api.sample("photograph_sample")["application"]
    assert application["stage"] == "review" and application["status"] == "ready_for_review"
    read_back = application["conversation"][-1]["text"]
    for part in ["Aryan Sharma", "15 August 1998", "Nashik", "4 2 2 0 0 1", "98765 43210", "2,40,000 rupees", "3 names"]:
        assert part in read_back
    assert "Sita" not in read_back  # long lists are summarised
    assert read_back.endswith("Say yes, or tell me what to change.")

    confirmed = api.say("yes, it is correct")
    assert confirmed["application"]["status"] == confirmed["application"]["stage"] == "confirmed"
    assert confirmed["end_call"] is True

    response = api.client.post(f"/application/{api.id}/generate-pdf")
    assert response.status_code == 200 and response.json()["pdf_ready"] is True
    pdf = api.client.get(f"/application/{api.id}/pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    reader = PdfReader(io.BytesIO(pdf.content))
    text = "\n".join(page.extract_text() for page in reader.pages)
    for part in [
        "APPLICATION COPY", "NOT A CERTIFICATE", "VERIFICATION PENDING", "Aryan Sharma", "Nashik", "Verification pending",
        "Carry these original documents", "Proof of residence", "draft placeholders",
    ]:
        assert part in text
    assert len(reader.pages[0].images) == 1  # the photograph

    history = api.client.get(f"/application/{api.id}/history").json()
    assert {"field_id", "old_value", "new_value", "source", "action", "at"} == set(history[0])
    assert "resolve_proposed" in {row["action"] for row in history}


def test_hindi_conflict_third_value_and_hindi_confirmation(api):
    api.create("ration_card", "hi")
    api.patch(**{**RATION_VALUES, "address": "Nagpur"})
    api.sample("photograph_sample")
    application = api.sample("residence_matching")["application"]
    assert application["stage"] == "resolving"
    third = api.say("मेरा पता मुंबई है")
    assert third["application"]["fields"]["address"]["value"] == "मुंबई"
    assert third["application"]["fields"]["address"]["status"] == "confirmed"
    assert third["application"]["stage"] == "review"
    done = api.say("हाँ सही है")
    assert done["application"]["stage"] == "confirmed" and done["end_call"]


@pytest.mark.parametrize(
    "answer",
    ["", "   ", "...", "ok", "okay", "maybe", "hmm", "I think so", "yes?", "is it correct?", "Thank you.",
     "Thanks for watching!", "[Music]", "ठीक है", "what did you say"],
)
def test_never_confirm_on_an_unclear_answer(ready, answer):
    result = ready.say(answer)
    assert result["application"]["status"] == "ready_for_review"
    assert result["application"]["stage"] == "review" and result["end_call"] is False
    assert "?" in result["reply"]  # asked again
    assert result["extracted"] == []


def test_empty_answer_adds_no_citizen_message(ready):
    before = len(ready.get()["conversation"])
    result = ready.say("")
    conversation = result["application"]["conversation"]
    assert len(conversation) == before + 1 and conversation[-1]["role"] == "assistant"


def test_yes_then_confirmed(ready):
    ready.say("hmm")
    assert ready.say("yes")["application"]["stage"] == "confirmed"


def test_bare_no_asks_which_detail_and_a_following_yes_does_not_confirm(ready):
    asked = ready.say("no")
    assert asked["reply"].startswith("No problem. What should I change?")
    result = ready.say("yes")
    assert result["application"]["stage"] == "review"
    assert result["reply"].count("Let me read it back to you.") == 1  # read back again
    assert ready.say("yes")["application"]["stage"] == "confirmed"


def test_correction_by_naming_the_detail(ready):
    ready.patch(family_member_names="Aryan, Sita, Ram")
    ready.say("no")
    question = ready.say("date of birth")
    assert question["reply"] == "Sure. And when were they born? The date, month and year, please."
    ready.say("")  # silence repeats the same question
    assert ready.get()["conversation"][-1]["text"].endswith("And when were they born? The date, month and year, please.")
    corrected = ready.say("16 August 1998")
    field = corrected["application"]["fields"]["date_of_birth"]
    # the old date came from a document, so the merge rules ask before replacing it
    assert field["status"] == "needs_confirmation" and corrected["application"]["stage"] == "resolving"
    settled = ready.say("second")
    assert settled["application"]["fields"]["date_of_birth"]["value"] == "1998-08-16"
    assert settled["application"]["stage"] == "review"


def test_a_reply_with_a_correction_never_confirms(ready):
    result = ready.say("yes, but change my income to 3 lakh")
    assert result["application"]["stage"] == "review"
    assert result["application"]["fields"]["annual_family_income"]["value"] == "300000"
    assert "3,00,000" in result["reply"]
    assert ready.say("yes")["application"]["stage"] == "confirmed"


def test_yes_does_not_confirm_values_that_were_never_read_out(ready):
    """The application changed since the read-back this client heard."""
    store = ready.container.workspace.store
    record = store.get_application(ready.id)
    record["state"]["fields"]["occupation"] = record["state"]["fields"]["full_name"]
    record["state"]["fields"]["annual_family_income"]["value"] = "999999"
    store.update_application(record)
    result = ready.say("yes")
    assert result["application"]["stage"] == "review"
    assert "9,99,999" in result["reply"]
    assert ready.say("yes")["application"]["stage"] == "confirmed"


@pytest.mark.parametrize("answer", ["", "yes", "no", "ok", "hmm", "I don't know", "both", "wait", "later", "Thank you."])
def test_never_resolve_on_an_unclear_answer(api, answer):
    api.create()
    api.patch(**{**RATION_VALUES, "address": "Nagpur"})
    api.sample("residence_matching")
    result = api.say(answer)
    field = result["application"]["fields"]["address"]
    assert (field["status"], field["value"], field["proposed"]["value"]) == ("needs_confirmation", "Nagpur", "Pune")
    assert result["application"]["stage"] == "resolving" and "first" in result["reply"].lower()


@pytest.mark.parametrize("answer,value", [("first", "Nagpur"), ("pahila", "Nagpur"), ("दूसरा", "Pune"),
                                          ("Pune", "Pune"), ("Nagpur", "Nagpur"), ("Mumbai", "Mumbai")])
def test_resolving_answers(api, answer, value):
    api.create()
    api.patch(**{**RATION_VALUES, "address": "Nagpur"})
    api.sample("residence_matching")
    field = api.say(answer)["application"]["fields"]["address"]
    assert (field["value"], field["status"]) == (value, "confirmed")


def test_a_spoken_resolution_is_recorded_as_voice(api):
    api.create()
    api.patch(**{**RATION_VALUES, "address": "Nagpur"})
    api.sample("residence_matching")
    field = api.say("Mumbai")["application"]["fields"]["address"]
    assert field["source"] == "voice"
    last = api.client.get(f"/application/{api.id}/history").json()[-1]
    assert (last["action"], last["source"], last["old_value"], last["new_value"]) == (
        "resolve_custom", "voice", "Nagpur", "Mumbai",
    )


@pytest.mark.parametrize("answer", ["that will work", "in a few years", "it is a good job"])
def test_vague_words_do_not_pick_a_field_to_change(ready, answer):
    result = ready.say(answer)
    assert result["application"]["stage"] == "review" and result["reply"].startswith("Sorry, I didn't quite follow that.")


def test_an_early_document_mismatch_waits_for_the_questions(api):
    api.create()
    api.say("I live in Nagpur")
    application = api.sample("residence_matching")["application"]
    assert application["stage"] == "collecting" and application["validation"]["conflicts"] == ["address"]
    for answer in ["9876543210", "2.4 lakh", "two", "Sita"]:
        turn = api.say(answer)
    assert turn["application"]["stage"] == "resolving" and "doesn't match" in turn["reply"]


def test_documents_stage_later_ends_the_call(api):
    api.create()
    api.patch(**RATION_VALUES)
    again = api.say("yes")
    assert again["application"]["stage"] == "documents" and again["end_call"] is False
    later = api.say("I'll upload it later")
    assert later["end_call"] is True and later["application"]["stage"] == "documents"
    assert "website" in later["reply"] and "WhatsApp" in later["reply"] and "call again" in later["reply"]
    assert "Proof of residence, Photograph" in later["reply"]


def test_non_chat_changes_append_the_next_prompt(api):
    api.create()
    start = len(api.get()["conversation"])
    application = api.patch(pincode="411001")  # the pending question is still the name
    assert len(application["conversation"]) == start
    application = api.patch(full_name="Aryan Sharma")
    assert application["conversation"][-1]["text"].startswith("And when were they born")
    application = api.patch(**RATION_VALUES)
    assert "Proof of residence" in application["conversation"][-1]["text"]
    uploaded = api.sample("residence_matching")
    assert "Photograph" in uploaded["application"]["conversation"][-1]["text"]
    deleted = api.delete(uploaded["document_id"])
    assert "Proof of residence" in deleted["conversation"][-1]["text"]


def test_changes_after_confirmation_drop_it(ready):
    ready.say("yes")
    ready.client.post(f"/application/{ready.id}/generate-pdf")
    application = ready.patch(annual_family_income="300000")
    assert application["status"] == "ready_for_review" and application["stage"] == "review"
    assert application["pdf_ready"] is False
    assert ready.client.get(f"/application/{ready.id}/pdf").status_code == 404
    assert not list(ready.data_dir.rglob("application.pdf"))
    assert ready.client.post(f"/application/{ready.id}/generate-pdf").status_code == 409

    ready.say("yes")
    changed = ready.say("change my address to Mumbai")
    assert changed["application"]["status"] == "collecting" and changed["application"]["stage"] == "resolving"
    assert changed["end_call"] is False
