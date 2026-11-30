"""The rule-based extractor and the deterministic reading of short replies."""
import pytest

from app import intents, services
from app.extractors.rules import RuleExtractor

RATION = services.get_service("ration_card")
INCOME = services.get_service("income_certificate")
DOMICILE = services.get_service("domicile_certificate")


def read(message, pending=None, service=INCOME, stage="collecting"):
    return RuleExtractor().extract(message, "en", pending, service, stage).fields


@pytest.mark.parametrize(
    "pending,message,expected",
    [
        ("full_name", "Aryan Sharma", "Aryan Sharma"),
        ("full_name", "मेरा नाम आर्यन शर्मा है", "आर्यन शर्मा"),
        ("full_name", "मैं आर्यन शर्मा हूँ", "आर्यन शर्मा"),
        ("address", "पुणे", "पुणे"),
        ("date_of_birth", "१५ ऑगस्ट १९९८", "1998-08-15"),
        ("annual_family_income", "about 2.5 lakh", "250000"),
        ("annual_family_income", "₹3,50,000", "350000"),
        ("annual_family_income", "५० हजार", "50000"),
        ("mobile", "+91 98765 43210", "9876543210"),
        ("pincode", "411 001", "411001"),
        ("occupation", "मी शेतकरी आहे", "शेतकरी"),
        ("occupation", "I am a farmer", "farmer"),
    ],
)
def test_answer_to_the_pending_question(pending, message, expected):
    assert read(message, pending)[pending] == expected


@pytest.mark.parametrize(
    "message,expected",
    [
        ("My name is Ravi Kumar.", {"full_name": "Ravi Kumar"}),
        ("I live in Pune", {"address": "Pune"}),
        ("My name is Ravi Kumar and I live in Flat 4, MG Road, Pune.", {"full_name": "Ravi Kumar", "address": "Flat 4, MG Road, Pune"}),
        ("My name is A. K. Sharma, I was born on 15th August 1998", {"full_name": "A. K. Sharma", "date_of_birth": "1998-08-15"}),
        ("मेरा नाम रवि कुमार है और मैं पुणे में रहता हूँ", {"full_name": "रवि कुमार", "address": "पुणे"}),
        ("माझे नाव प्रिया पाटील आहे आणि मी नाशिकमध्ये राहते", {"full_name": "प्रिया पाटील", "address": "नाशिक"}),
        ("मी पुणे येथे राहतो", {"address": "पुणे"}),
        ("My father's name is Suresh Sharma", {"guardian_name": "Suresh Sharma"}),
        ("मेरे पिता का नाम सुरेश शर्मा है", {"guardian_name": "सुरेश शर्मा"}),
        ("माझ्या वडिलांचे नाव सुरेश शर्मा आहे", {"guardian_name": "सुरेश शर्मा"}),
        ("माझी जन्मतारीख १५ ऑगस्ट १९९८ आहे", {"date_of_birth": "1998-08-15"}),
        ("मेरा मोबाइल नंबर ९८७६५४३२१० है", {"mobile": "9876543210"}),
        ("माझे वार्षिक उत्पन्न २ लाख आहे", {"annual_family_income": "200000"}),
        ("मेरी सालाना आय 3 लाख है", {"annual_family_income": "300000"}),
        ("pin code 411001, mobile number 9876543210", {"pincode": "411001", "mobile": "9876543210"}),
        ("मैं किसान हूँ और पुणे में रहता हूँ", {"occupation": "किसान", "address": "पुणे"}),
        ("change my address to Nagpur", {"address": "Nagpur"}),
        ("no, address is Nagpur", {"address": "Nagpur"}),
    ],
)
def test_labelled_statements(message, expected):
    assert read(message) == expected


def test_family_and_residence_statements():
    assert read("We are 4 members", service=RATION) == {"family_members_count": "4"}
    assert read("चार", "family_members_count", RATION) == {"family_members_count": "4"}
    assert read("हमारे परिवार में 5 सदस्य हैं", service=RATION) == {"family_members_count": "5"}
    names = read("Aryan, Sita and Ram", "family_member_names", RATION)
    assert names == {"family_member_names": "Aryan, Sita and Ram"}
    assert read("I live in Pune for 12 years", service=DOMICILE) == {"address": "Pune", "years_of_residence": "12"}
    assert read("मी १२ वर्षांपासून पुण्यात राहतो", service=DOMICILE)["years_of_residence"] == "12"


@pytest.mark.parametrize(
    "pending,message",
    [
        ("full_name", "hello"), ("full_name", "I don't know"), ("full_name", "पता नहीं"), ("full_name", "yes"),
        ("full_name", "what do you mean?"), ("full_name", "wait a minute"), ("full_name", "I want an income certificate"),
        ("annual_family_income", "20000 per month"), ("annual_family_income", "15-08-1998"),
        ("date_of_birth", "I was born in 1998"),
    ],
)
def test_unclear_answers_are_not_guessed(pending, message):
    assert read(message, pending) == {}


@pytest.mark.parametrize("message", ["wait", "I am not sure", "both", "दोनों", "give me a minute", "yes", "second"])
def test_resolving_ignores_chatter(message):
    assert read(message, "address", stage="resolving") == {}


def test_resolving_accepts_plain_or_labelled_values():
    assert read("Mumbai", "address", stage="resolving") == {"address": "Mumbai"}
    assert read("it is 411002", "pincode", stage="resolving") == {"pincode": "411002"}
    assert read("my address is Mumbai", "address", stage="resolving") == {"address": "Mumbai"}
    assert read("give me 2 minutes", "annual_family_income", stage="resolving") == {}


def test_no_bare_answers_in_documents_or_review():
    assert read("Mumbai", "address", stage="documents") == {}
    assert read("Mumbai", None, stage="review") == {}


@pytest.mark.parametrize(
    "intent,phrases",
    [
        ("yes", ["yes", "Yes, it is correct.", "haan", "ha", "ho", "hoy", "हाँ", "हो", "होय", "हां जी", "बरोबर आहे"]),
        ("no", ["no", "nahi", "nako", "नहीं", "नाही", "नको", "That's wrong"]),
        ("choose_current", ["first", "the first one", "pehla", "pahila", "पहला", "पहिले", "पहला वाला"]),
        ("choose_proposed", ["second", "dusra", "दूसरा", "दुसरे", "the second one is correct"]),
        ("later", ["later", "skip", "बाद में", "नंतर", "I'll upload it later"]),
    ],
)
def test_short_replies(intent, phrases):
    for phrase in phrases:
        assert intents.detect(phrase) == intent, phrase


@pytest.mark.parametrize(
    "message", ["ok", "ठीक है", "maybe", "is it correct?", "yes?", "I think so", "correct it", "yes but change my address", ""]
)
def test_doubtful_replies_are_not_yes(message):
    assert intents.detect(message) != "yes"


def test_polite_words_do_not_hide_a_yes_and_later_is_not_found_inside_addresses():
    assert intents.detect("yes please confirm") == "yes"
    assert intents.detect("जी नहीं") == "no"
    address = "रेलवे स्टेशन के बाद, पुणे"
    assert intents.detect(address) is None and read(address, "address") == {"address": address}
    assert intents.wants_later("मैं बाद में भेज दूंगा") and intents.wants_later("skip this for now please")


def test_silence_detection():
    for text in ["", "   ", "...", "?!", "।"]:
        assert intents.is_silent(text, "text")
    for text in ["Thank you.", "Thanks for watching!", "you", "[Music]", "(silence)", "धन्यवाद"]:
        assert intents.is_silent(text, "voice")
        assert not intents.is_silent(text, "text")
    assert not intents.is_silent("हो", "voice") and not intents.is_silent("no", "voice")
