"""How a helpful person on the phone would say it. Form labels and questions stay formal; this is the spoken side."""
from __future__ import annotations

_ASK = {
    "full_name": {
        "en": "So, what's your full name?",
        "hi": "तो सबसे पहले, आपका पूरा नाम क्या है?",
        "mr": "तर सुरुवातीला, तुमचं पूर्ण नाव सांगाल का?",
    },
    "ration_card.full_name": {
        "en": "Let's start with the head of your family. What's their full name?",
        "hi": "चलिए, परिवार के मुखिया से शुरू करते हैं। उनका पूरा नाम क्या है?",
        "mr": "चला, कुटुंब प्रमुखापासून सुरुवात करूया. त्यांचं पूर्ण नाव काय आहे?",
    },
    "guardian_name": {
        "en": "And your father's or husband's name?",
        "hi": "और आपके पिता या पति का नाम?",
        "mr": "आणि तुमच्या वडिलांचं किंवा पतीचं नाव?",
    },
    "date_of_birth": {
        "en": "When were you born? Just tell me the date, month and year.",
        "hi": "आपका जन्म कब हुआ था? तारीख, महीना और साल बता दीजिए।",
        "mr": "तुमचा जन्म कधी झाला? तारीख, महिना आणि वर्ष सांगा.",
    },
    "ration_card.date_of_birth": {
        "en": "And when were they born? The date, month and year, please.",
        "hi": "और उनका जन्म कब हुआ था? तारीख, महीना और साल बता दीजिए।",
        "mr": "आणि त्यांचा जन्म कधी झाला? तारीख, महिना आणि वर्ष सांगा.",
    },
    "place_of_birth": {
        "en": "And where were you born?",
        "hi": "और आपका जन्म कहाँ हुआ था?",
        "mr": "आणि तुमचा जन्म कुठे झाला?",
    },
    "mobile": {
        "en": "Which mobile number can we reach you on?",
        "hi": "आपका मोबाइल नंबर क्या है?",
        "mr": "तुमचा मोबाईल नंबर काय आहे?",
    },
    "address": {
        "en": "Where do you live? Take your time and tell me the full address.",
        "hi": "आप कहाँ रहते हैं? आराम से पूरा पता बता दीजिए।",
        "mr": "तुम्ही कुठे राहता? सावकाश पूर्ण पत्ता सांगा.",
    },
    "district": {
        "en": "Which district is that in?",
        "hi": "यह किस ज़िले में आता है?",
        "mr": "हे कोणत्या जिल्ह्यात येतं?",
    },
    "pincode": {
        "en": "And the PIN code there?",
        "hi": "और वहाँ का पिन कोड?",
        "mr": "आणि तिथला पिन कोड?",
    },
    "occupation": {
        "en": "What do you do for work?",
        "hi": "आप काम क्या करते हैं?",
        "mr": "तुम्ही काय काम करता?",
    },
    "annual_family_income": {
        "en": "Roughly how much does your whole family earn in a year?",
        "hi": "आपका पूरा परिवार साल में लगभग कितना कमा लेता है?",
        "mr": "तुमचं संपूर्ण कुटुंब वर्षाला साधारण किती कमावतं?",
    },
    "years_of_residence": {
        "en": "How many years have you been living in this state?",
        "hi": "आप इस राज्य में कितने साल से रह रहे हैं?",
        "mr": "तुम्ही या राज्यात किती वर्षांपासून राहत आहात?",
    },
    "family_members_count": {
        "en": "How many people are there in your family, counting the head?",
        "hi": "मुखिया को मिलाकर आपके परिवार में कितने लोग हैं?",
        "mr": "प्रमुखाला धरून तुमच्या कुटुंबात किती जण आहेत?",
    },
}

_MEMBER = {
    "only": {
        "en": "What's the other person's name?",
        "hi": "दूसरे सदस्य का नाम क्या है?",
        "mr": "दुसऱ्या सदस्याचं नाव काय आहे?",
    },
    "first": {
        "en": "Apart from the head, that's {total} people. Who's the first one?",
        "hi": "मुखिया के अलावा {total} लोग हुए। पहले सदस्य का नाम बताइए।",
        "mr": "प्रमुखाशिवाय {total} जण झाले. पहिल्या सदस्याचं नाव सांगा.",
    },
    "next": {
        "en": "And who's next, number {number}?",
        "hi": "और सदस्य नंबर {number} का नाम?",
        "mr": "आणि सदस्य क्रमांक {number} चं नाव?",
    },
    "last": {
        "en": "And who's the last one, number {number}?",
        "hi": "और आख़िरी, सदस्य नंबर {number} का नाम?",
        "mr": "आणि शेवटचं, सदस्य क्रमांक {number} चं नाव?",
    },
}

# Said when there is nothing more particular to say; they take turns.
ACKS = {
    "en": ["Got it.", "Okay, great.", "Perfect.", "Alright, thanks.", "Lovely."],
    "hi": ["ठीक है।", "बहुत बढ़िया।", "अच्छा, समझ गया।", "शुक्रिया।", "हाँ, हो गया।"],
    "mr": ["ठीक आहे.", "छान.", "बरं, समजलं.", "धन्यवाद.", "हो, झालं."],
}


def question(service_id: str, spec: dict, language: str) -> str:
    said = _ASK.get(f"{service_id}.{spec['id']}") or _ASK.get(spec["id"]) or spec["question"]
    return said[language]


def member(number: int, total: int, language: str) -> str:
    kind = "only" if total == 1 else "first" if number == 1 else "last" if number == total else "next"
    return _MEMBER[kind][language].format(number=number, total=total)


def ack(language: str, turn: int) -> str:
    return ACKS[language][turn % len(ACKS[language])]


def opening_lines(service: dict, language: str) -> list[str]:
    """Everything certain to be said on this call, so its audio can be prepared."""
    return [question(service["id"], spec, language) for spec in service["fields"] if spec["required"]] + ACKS[language]