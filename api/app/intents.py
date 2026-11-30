"""Deterministic reading of short spoken replies in English, Hindi and Marathi.

Matching is deliberately strict: the whole utterance has to be a known phrase. Anything else is
not a yes, so nothing is ever confirmed or resolved on a doubtful answer.
"""
from __future__ import annotations

import re

from .normalize import nfc, text_key

_YES = [
    "yes", "yeah", "yep", "yes correct", "yes it is", "yes it's correct", "yes it is correct", "yes that's correct",
    "yes that is correct", "yes all correct", "yes everything is correct", "correct", "that's correct",
    "that is correct", "it's correct", "it is correct", "all correct", "everything is correct", "that's right",
    "that is right", "yes that's right", "confirm", "yes confirm", "confirm it", "yes confirm it", "i confirm",
    "yes i confirm", "haan", "ha", "han", "haa", "haan ji", "ji haan", "ho", "hoy", "haan sahi hai", "sahi hai",
    "barobar", "barobar aahe", "ho barobar aahe",
    "हाँ", "हां", "हा", "जी हाँ", "जी हां", "हाँ जी", "हां जी", "हाँ सही है", "हां सही है", "सही है",
    "बिल्कुल सही", "बिल्कुल सही है", "सब सही है", "हाँ सब सही है", "हां सब सही है", "सब कुछ सही है",
    "पुष्टि करें", "पुष्टि करता हूँ", "पुष्टि करती हूँ", "हाँ पुष्टि करें", "हां पुष्टि करें", "हाँ बिल्कुल",
    "हो", "होय", "हो बरोबर", "हो बरोबर आहे", "होय बरोबर आहे", "बरोबर", "बरोबर आहे", "सर्व बरोबर आहे",
    "सगळं बरोबर आहे", "सगळे बरोबर आहे", "हो सर्व बरोबर आहे", "पुष्टी करा", "हो पुष्टी करा", "हो नक्की",
]
_NO = [
    "no", "nope", "no it is not", "not correct", "no not correct", "wrong", "it is wrong", "it's wrong",
    "that's wrong", "that is wrong", "not right", "incorrect", "nahi", "nahin", "nahi nahi", "nako",
    "nahi galat hai", "galat hai",
    "नहीं", "नही", "जी नहीं", "गलत", "गलत है", "सही नहीं", "सही नहीं है", "नहीं गलत है",
    "नाही", "नको", "चूक", "चूक आहे", "चुकीचे आहे", "चुकीचं आहे", "बरोबर नाही", "नाही बरोबर नाही",
]
_FIRST = ["first", "1st", "pehla", "pahla", "pehle", "pehli", "pahila", "pahili", "pahile",
          "पहला", "पहले", "पहली", "पहिला", "पहिले", "पहिली", "पहिलं", "पहिल्या"]
_SECOND = ["second", "2nd", "dusra", "doosra", "dusre", "dusri", "dusara",
           "दूसरा", "दूसरे", "दूसरी", "दुसरा", "दुसरे", "दुसरी", "दुसरं", "दुसऱ्या"]
_LATER = [
    "later", "skip", "skip it", "skip for now", "not now", "i will do it later", "i'll do it later",
    "i will upload later", "i'll upload later", "i will upload it later", "i'll upload it later", "upload later",
    "do it later", "i don't have it", "i don't have it now", "baad mein", "baad me", "baad mein karunga",
    "nantar", "nantar karto",
    "बाद में", "बाद में करूंगा", "बाद में करूँगा", "बाद में करूंगी", "बाद में भेजूंगा", "बाद में भेजूंगी",
    "अभी नहीं", "अभी मेरे पास नहीं है", "मेरे पास नहीं है", "रहने दो", "छोड़ दो",
    "नंतर", "नंतर करतो", "नंतर करते", "नंतर पाठवतो", "नंतर पाठवते", "आत्ता नाही", "आता नाही",
    "माझ्याकडे नाही", "माझ्याकडे आत्ता नाही", "राहू द्या",
]
_LATER_WORDS = {text_key(w) for w in ["later", "skip", "बाद", "नंतर", "baad", "nantar"]}
_POLITE = {text_key(w) for w in ["please", "sir", "madam", "ji", "जी", "सर", "मॅडम"]}
_SILENCE = {
    text_key(w)
    for w in [
        "thank you", "thank you very much", "thanks for watching", "thank you for watching", "thanks for listening",
        "please subscribe", "subscribe", "like and subscribe", "bye", "bye bye", "you", "the end", "music",
        "silence", "blank audio", "subtitles by the amara org community",
        "धन्यवाद", "देखने के लिए धन्यवाद", "वीडियो देखने के लिए धन्यवाद", "सब्सक्राइब करें",
        "चैनल को सब्सक्राइब करें", "पाहिल्याबद्दल धन्यवाद", "सबस्क्राईब करा",
    ]
}


def _keys(phrases) -> set[str]:
    return {text_key(p) for p in phrases}


def _choice_forms(ordinals, number_word) -> set[str]:
    templates = [
        "{o}", "the {o}", "{o} one", "the {o} one", "{o} option", "{o} one is correct", "the {o} one is correct",
        "the {o} one is right", "{o} is correct", "{o} वाला", "{o} वाली", "{o} वाले", "{o} wala", "{o} wali",
        "{o} सही है", "{o} वाला सही है", "{o} वाली सही है", "{o} बरोबर आहे", "{o} पर्याय", "{o} विकल्प",
    ]
    forms = [template.format(o=o) for o in ordinals for template in templates]
    forms += [f"number {number_word}", f"option {number_word}"]
    return _keys(forms)


_TABLE = {
    "yes": _keys(_YES),
    "no": _keys(_NO),
    "choose_current": _choice_forms(_FIRST, "one"),
    "choose_proposed": _choice_forms(_SECOND, "two"),
    "later": _keys(_LATER),
}
_NEGATION = re.compile(
    nfc(r"\b(?:no|not|don'?t|never|wrong|incorrect|nahi|nako)\b|नहीं|नही(?![ऀ-ॿ])|नाही|नको|गलत|चूक|चुकी"),
    re.IGNORECASE,
)


def detect(message: str) -> str | None:
    """"yes", "no", "choose_current", "choose_proposed", "later" or None."""
    if message.rstrip().endswith(("?", "？")):
        return None
    words = [w for w in text_key(message).split() if w not in _POLITE]
    # "हाँ हाँ", "no no"
    words = [w for i, w in enumerate(words) if i == 0 or w != words[i - 1]]
    key = " ".join(words)
    if not key:
        return None
    for intent, phrases in _TABLE.items():
        if key in phrases:
            return intent
    return None


def wants_later(message: str) -> bool:
    """Looser than ``detect``, for the documents stage only: "बाद" also occurs inside addresses."""
    words = text_key(message).split()
    return detect(message) == "later" or (len(words) <= 10 and bool(_LATER_WORDS & set(words)))


def has_negation(message: str) -> bool:
    return bool(_NEGATION.search(nfc(message)))


def is_silent(message: str, channel: str) -> bool:
    """Nothing, punctuation only, or text that speech-to-text invents from silence."""
    if not any(ch.isalnum() for ch in message):
        return True
    if channel != "voice":
        return False
    stripped = message.strip()
    if re.fullmatch(r"[\[(（【♪].*[\])）】♪]", stripped):
        return True
    return text_key(stripped) in _SILENCE
