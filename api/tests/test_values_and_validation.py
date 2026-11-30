"""Canonical forms, field validation and application validation."""
import pytest

from app import services
from app.merge import new_field, observe
from app.normalize import find_amount, find_date
from app.validation import validate_application
from app.values import comparison_key, validate_value


@pytest.mark.parametrize(
    "raw",
    [
        "15-08-1998", "15/08/1998", "15.08.1998", "15 08 1998", "1998-08-15", "15 August 1998", "15th Aug, 1998",
        "August 15, 1998", "15 अगस्त 1998", "१५ ऑगस्ट १९९८", "१५/०८/१९९८",
    ],
)
def test_dates_become_iso(raw):
    assert validate_value("date", raw) == ("1998-08-15", None)


@pytest.mark.parametrize("raw", ["31-02-1998", "15-08-2999", "15-08-1850", "15/08/98", "yesterday", "1998"])
def test_bad_dates_are_rejected(raw):
    assert validate_value("date", raw)[1] == "date"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("240000", "240000"), ("2,40,000", "240000"), ("₹3,50,000", "350000"), ("Rs. 3,50,000/-", "350000"),
        ("2.5 lakh", "250000"), ("50 thousand", "50000"), ("1 crore", "10000000"), ("50k", "50000"),
        ("२,४०,०००", "240000"), ("ढाई लाख", "250000"), ("अडीच लाख", "250000"), ("दो लाख पचास हजार", "250000"),
        ("2 lakh 50 thousand", "250000"), ("३ लाख रुपये", "300000"),
    ],
)
def test_amounts_become_plain_digits(raw, expected):
    assert validate_value("number", raw) == (expected, None)


@pytest.mark.parametrize("raw", ["-5", "2.5", "about 50", "five or six", "1 2"])
def test_bad_numbers_are_rejected(raw):
    assert validate_value("number", raw)[1] == "number"


def test_amount_search_does_not_guess():
    assert find_amount("I have 2 sons and earn 3 lakh") == "300000"
    assert find_amount("between 2 and 3") is None
    assert find_amount("forty-five thousand") is None  # partly understood is not understood
    assert find_amount("15-08-1998") is None
    assert find_date("I was born in 1998") is None


@pytest.mark.parametrize("raw", ["9876543210", "+91 98765 43210", "+919876543210", "098765-43210", "९८७६५४३२१०"])
def test_phone_is_ten_digits(raw):
    assert validate_value("phone", raw) == ("9876543210", None)


def test_phone_pincode_and_limits():
    assert validate_value("phone", "12345")[1] == "phone"
    assert validate_value("phone", "1876543210")[1] == "phone"
    assert validate_value("pincode", "411 001") == ("411001", None)
    assert validate_value("pincode", "041100")[1] == "pincode"
    assert validate_value("text", "  Aryan   Sharma ") == ("Aryan Sharma", None)
    assert validate_value("text", "x" * 201)[1] == "too_long"
    assert validate_value("textarea", "...")[1] == "text"
    assert validate_value("number", "121", "years_of_residence")[1] == "years"
    assert validate_value("number", "0", "family_members_count")[1] == "members"
    assert validate_value("number", "51", "family_members_count")[1] == "members"


def test_comparison_keys():
    assert comparison_key("Flat 2, MG Road", "textarea") == comparison_key("flat 2 mg road.", "textarea")
    assert comparison_key("+91 9876543210", "phone") == comparison_key("9876543210", "phone")
    assert comparison_key("पुणे", "textarea") != comparison_key("पण", "textarea")  # matras matter


def test_services_match_the_contract():
    all_services = services.all_services()
    assert list(all_services) == ["income_certificate", "domicile_certificate", "ration_card"]
    for service in all_services.values():
        assert service["requirements_verified"] is False
        assert [d["id"] for d in service["documents"]] == ["residence_proof", "photograph"]
        sections = {s["id"] for s in service["sections"]}
        for spec in service["fields"]:
            assert spec["section"] in sections
            assert spec["type"] in ("text", "textarea", "date", "number", "phone", "pincode")
            assert set(spec["label"]) == set(spec["question"]) == {"en", "hi", "mr"}
    assert [f["id"] for f in all_services["ration_card"]["fields"]] == [
        "full_name", "date_of_birth", "address", "pincode", "mobile", "annual_family_income",
        "family_members_count", "family_member_names",
    ]


def _blank(service_id):
    service = services.get_service(service_id)
    return service, {f["id"]: new_field() for f in service["fields"]}


def test_application_validation():
    service, fields = _blank("ration_card")
    result = validate_application(fields, [], service, "en")
    assert not result["ready"]
    assert result["missing_documents"] == ["residence_proof", "photograph"]
    assert result["progress"] == {"required_total": 8, "required_filled": 0, "documents_required": 2, "documents_received": 0}

    for spec in service["fields"]:
        value = {"date": "1998-08-15", "number": "3", "phone": "9876543210", "pincode": "411001"}.get(spec["type"], "Pune")
        if spec["id"] == "family_member_names":
            value = "Sita, Ram"  # a family of three has two names besides the head
        observe(fields[spec["id"]], value, "voice", "t", spec["type"])
    documents = [
        {"document_type": "residence_proof", "status": "needs_review", "filename": "a.pdf"},
        {"document_type": "photograph", "status": "received", "filename": "p.png"},
    ]
    result = validate_application(fields, documents, service, "en")
    assert result["ready"] and result["progress"]["documents_received"] == 2
    assert result["warnings"][0]["field_id"] == "residence_proof"  # needs_review counts, but warns

    documents[1]["status"] = "failed"
    assert validate_application(fields, documents, service, "en")["missing_documents"] == ["photograph"]

    fields["pincode"]["value"] = "abc"
    observe(fields["address"], "Nashik", "document", "t", "textarea", document_id="DOC-1")
    result = validate_application(fields, documents, service, "hi")
    assert result["errors"][0]["field_id"] == "pincode" and "पिन कोड" in result["errors"][0]["message"]
    assert result["conflicts"] == ["address"] and not result["ready"]


def test_warning_when_value_differs_from_a_document():
    service, fields = _blank("ration_card")
    observe(fields["address"], "Pune", "document", "t", "textarea", document_id="DOC-1")
    fields["address"]["value"] = "Mumbai"
    warnings = validate_application(fields, [], service, "en")["warnings"]
    assert warnings == [{"field_id": "address", "message": "Current address differs from an uploaded document."}]
