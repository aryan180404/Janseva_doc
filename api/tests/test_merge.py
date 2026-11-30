"""Every merge rule, including the amendments."""
import pytest

from app import merge

AT = "2026-01-01T00:00:00+00:00"


def observe(field, value, source, document_id=None, field_type="textarea"):
    return merge.observe(field, value, source, AT, field_type, document_id=document_id, confidence=0.8)


def doc(field, value, document_id="DOC-1", field_type="textarea"):
    return observe(field, value, "document", document_id, field_type)


@pytest.mark.parametrize("source,status", [("voice", "user_reported"), ("text", "user_reported"), ("document", "ocr_extracted")])
def test_rule1_missing_field_takes_the_new_value(source, status):
    field = merge.new_field()
    rows = observe(field, "Pune", source, "DOC-1" if source == "document" else None)
    assert (field["value"], field["status"], field["source"]) == ("Pune", status, source)
    assert rows[0]["action"] == "set" and field["evidence"][0]["value"] == "Pune"


def test_rule1_manual_value_on_missing_field():
    field = merge.new_field()
    merge.manual_edit(field, "Pune", AT, "textarea")
    assert (field["status"], field["source"]) == ("user_reported", "manual")


@pytest.mark.parametrize("same", ["pune", "  PUNE ", "Pune."])
def test_rule2_same_value_only_adds_evidence(same):
    field = merge.new_field()
    doc(field, "Pune")
    assert observe(field, same, "voice") == []
    assert (field["value"], field["status"]) == ("Pune", "ocr_extracted")  # status unchanged
    assert [e["source"] for e in field["evidence"]] == ["document", "voice"]


def test_rule2_canonical_comparison_for_typed_fields():
    field = merge.new_field()
    doc(field, "1998-08-15", field_type="date")
    assert observe(field, "15 August 1998", "voice", field_type="date") == []
    assert field["status"] == "ocr_extracted"


def test_rule3_document_that_differs_proposes():
    field = merge.new_field()
    observe(field, "Pune", "voice")
    rows = doc(field, "Nashik")
    assert (field["value"], field["status"]) == ("Pune", "needs_confirmation")
    assert field["proposed"] == {"value": "Nashik", "source": "document", "document_id": "DOC-1", "confidence": 0.8}
    assert rows[0]["action"] == "conflict" and rows[0]["new_value"] == "Nashik"


def test_rule4_correction_of_a_user_only_value_overwrites():
    field = merge.new_field()
    observe(field, "Pune", "voice")
    rows = observe(field, "Nagpur", "text")
    assert (field["value"], field["status"], field["previous_value"]) == ("Nagpur", "user_reported", "Pune")
    assert rows[0]["action"] == "correction"


@pytest.mark.parametrize("setup", ["document", "document_backed", "confirmed"])
def test_rule5_difference_from_backed_or_confirmed_value_conflicts(setup):
    field = merge.new_field()
    if setup == "document":
        doc(field, "Pune")
    else:
        observe(field, "Pune", "voice")
        if setup == "document_backed":
            doc(field, "pune")
        else:
            merge.confirm(field, AT)
    observe(field, "Nagpur", "voice")
    assert (field["value"], field["status"], field["proposed"]["value"]) == ("Pune", "needs_confirmation", "Nagpur")


def test_rule6_manual_edit_overwrites_and_clears_proposed():
    field = merge.new_field()
    doc(field, "Pune")
    observe(field, "Nashik", "voice")
    merge.manual_edit(field, "Mumbai", AT, "textarea")
    assert (field["value"], field["status"], field["proposed"]) == ("Mumbai", "user_reported", None)
    # the document evidence stays, so validation can warn
    assert any(e["source"] == "document" for e in field["evidence"])


def test_resaving_an_unchanged_value_is_not_an_edit():
    field = merge.new_field()
    doc(field, "Pune")
    assert merge.manual_edit(field, "Pune", AT, "textarea") == []
    assert field["status"] == "ocr_extracted"


def test_rule7_newer_conflicting_value_replaces_proposed_only():
    field = merge.new_field()
    doc(field, "Pune")
    doc(field, "Nashik", "DOC-2")
    doc(field, "Nagpur", "DOC-3")
    assert (field["value"], field["proposed"]["value"]) == ("Pune", "Nagpur")
    observe(field, "Mumbai", "voice")
    assert (field["value"], field["status"], field["proposed"]["value"]) == ("Pune", "needs_confirmation", "Mumbai")
    assert {e["value"] for e in field["evidence"]} == {"Pune", "Nashik", "Nagpur", "Mumbai"}


def test_matching_evidence_does_not_close_a_conflict():
    field = merge.new_field()
    doc(field, "Pune")
    observe(field, "Nashik", "voice")
    observe(field, "Pune", "text")
    assert field["status"] == "needs_confirmation" and field["proposed"]["value"] == "Nashik"


def test_rereading_a_document_does_not_reopen_a_settled_conflict():
    field = merge.new_field()
    observe(field, "Pune", "voice")
    doc(field, "Nashik")
    merge.resolve(field, "current", AT, "textarea")
    assert doc(field, "Nashik") == []
    assert (field["value"], field["status"]) == ("Pune", "confirmed")


def test_clearing_with_empty_string():
    field = merge.new_field()
    doc(field, "Pune")
    rows = merge.manual_edit(field, "", AT, "textarea")
    assert (field["value"], field["status"], field["previous_value"]) == (None, "missing", "Pune")
    assert rows[0]["action"] == "cleared"
    doc(field, "Pune")  # reading the same document again fills it again
    assert field["value"] == "Pune"


@pytest.mark.parametrize("choice,custom,value", [("current", None, "Pune"), ("proposed", None, "Nashik"), ("custom", "Nagpur", "Nagpur")])
def test_resolve(choice, custom, value):
    field = merge.new_field()
    observe(field, "Pune", "voice")
    doc(field, "Nashik")
    rows = merge.resolve(field, choice, AT, "textarea", custom)
    assert (field["value"], field["status"], field["proposed"]) == (value, "confirmed", None)
    assert rows[0]["action"] == f"resolve_{choice}"
    assert "status_before_conflict" not in field


def test_resolve_errors():
    field = merge.new_field()
    with pytest.raises(merge.MergeError):
        merge.resolve(field, "current", AT, "textarea")
    observe(field, "Pune", "voice")
    doc(field, "Nashik")
    with pytest.raises(ValueError):
        merge.resolve(field, "custom", AT, "textarea", None)


def test_confirm_rules():
    field = merge.new_field()
    with pytest.raises(merge.MergeError):
        merge.confirm(field, AT)
    observe(field, "Pune", "voice")
    assert merge.confirm(field, AT)[0]["action"] == "confirm"
    assert field["status"] == "confirmed" and merge.confirm(field, AT) == []
    doc(field, "Nashik")
    with pytest.raises(merge.MergeError):
        merge.confirm(field, AT)


def test_delete_returns_extracted_only_value_to_missing():
    field = merge.new_field()
    doc(field, "Pune")
    rows = merge.remove_document(field, "DOC-1", AT, "textarea")
    assert (field["value"], field["status"], field["evidence"]) == (None, "missing", [])
    assert rows[-1]["action"] == "document_deleted"


def test_delete_keeps_confirmed_and_citizen_reported_values():
    confirmed = merge.new_field()
    doc(confirmed, "Pune")
    merge.confirm(confirmed, AT)
    merge.remove_document(confirmed, "DOC-1", AT, "textarea")
    assert (confirmed["value"], confirmed["status"]) == ("Pune", "confirmed")

    said_too = merge.new_field()
    doc(said_too, "Pune")
    observe(said_too, "pune", "voice")
    merge.remove_document(said_too, "DOC-1", AT, "textarea")
    assert (said_too["value"], said_too["status"], said_too["source"]) == ("Pune", "user_reported", "voice")


def test_delete_keeps_value_supported_by_another_document():
    field = merge.new_field()
    doc(field, "Pune")
    doc(field, "Pune", "DOC-2")
    merge.remove_document(field, "DOC-1", AT, "textarea")
    assert (field["value"], field["status"]) == ("Pune", "ocr_extracted")


def test_delete_drops_a_proposal_from_that_document():
    field = merge.new_field()
    observe(field, "Pune", "voice")
    doc(field, "Nashik")
    merge.remove_document(field, "DOC-1", AT, "textarea")
    assert (field["value"], field["status"], field["proposed"]) == ("Pune", "user_reported", None)


def test_delete_of_current_side_leaves_the_citizens_claim():
    field = merge.new_field()
    doc(field, "Pune")
    observe(field, "Nashik", "voice")
    merge.remove_document(field, "DOC-1", AT, "textarea")
    assert (field["value"], field["status"], field["proposed"]) == ("Nashik", "user_reported", None)
