"""Rule-based extractor for English, Hindi and Marathi.

Understood: labelled statements ("my name is X", "मी पुणे येथे राहतो"), a bare answer to the
question that was asked, and short yes/no/first/second replies (intents.py). Anything unclear is
left out rather than guessed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .. import intents, normalize, services
from ..values import validate_value
from ..aadhaar import PLACEHOLDER
from .base import Extraction, accept_fields

_END = "(?![ऀ-ॿ])"  # \b does not work next to Devanagari vowel signs
_START = "(?<![ऀ-ॿ])"


def _compile(pattern: str) -> re.Pattern:
    """In these patterns " ?" means optional whitespace and " " means required whitespace."""
    pattern = normalize.nfc(pattern).replace(" ?", r"\s*").replace(" ", r"\s+")
    return re.compile(pattern, re.IGNORECASE)


# Statements where the value follows the trigger.
_TRIGGERS = [
    (field_id, _compile(pattern))
    for field_id, patterns in {
        "full_name": [
            r"\bmy (?:full |complete )?name(?:'s| is)\b",
            r"\bi am called\b",
            r"^myself\b",
            rf"{_START}मेरा (?:पूरा )?नाम{_END}(?: है{_END})?",
            rf"{_START}(?:माझे|माझं) (?:पूर्ण )?नाव{_END}(?: आहे{_END})?",
            r"\bmer[ae]a? naam\b",
            r"\b(?:maza|majha|majhe|maze) (?:naav|nav)\b",
        ],
        "guardian_name": [
            r"\b(?:my )?(?:father|husband)(?:'s|s)? name(?:'s| is)?\b",
            rf"(?:{_START}मेरे )?{_START}(?:पिता|पति)(?: ?जी)? का नाम{_END}(?: है{_END})?",
            rf"(?:{_START}माझ्या )?{_START}(?:वडिलां|वडीलां|पती|नवऱ्या|यजमानां)(?:चे|चं) नाव{_END}(?: आहे{_END})?",
        ],
        "date_of_birth": [
            r"\b(?:my )?(?:date of birth|dob|birth ?date|birthday)\b(?: is\b)?",
            r"\b(?:i was )?born on\b",
            rf"(?:{_START}मेरी )?{_START}जन्म ?(?:तिथि|तारीख|दिनांक){_END}",
            rf"(?:{_START}माझी )?{_START}जन्म ?(?:तारीख|दिनांक){_END}",
        ],
        "mobile": [
            r"\b(?:my )?(?:mobile|phone|contact)(?: number| no\.?)?\b(?: is\b)?",
            rf"(?:{_START}(?:मेरा|माझा) )?{_START}(?:मोबाइल|मोबाईल|फ़ोन|फोन)(?: ?(?:नंबर|नम्बर|क्रमांक))?{_END}",
        ],
        "address": [
            r"\bi (?:live|stay|reside) (?:in|at)\b",
            r"\bi(?: am|'m| have been| have)? (?:living|staying|residing|lived|stayed) (?:in|at)\b",
            r"\bmy (?:current |present |home )?address\b(?: is\b)?",
            rf"{_START}मेरा (?:वर्तमान |मौजूदा )?पता{_END}(?: है{_END})?",
            rf"{_START}माझा (?:सध्याचा )?पत्ता{_END}(?: आहे{_END})?",
        ],
        "previous_address": [
            r"\bmy (?:previous|old|earlier) address\b(?: is\b| was\b)?",
            r"\bi (?:used to live|previously lived|lived earlier|lived previously) (?:in|at)\b",
            rf"(?:{_START}मेरा )?{_START}(?:पिछला|पुराना) पता{_END}(?: (?:था|है){_END})?",
            rf"(?:{_START}माझा )?{_START}(?:आधीचा|जुना) पत्ता{_END}(?: (?:होता|आहे){_END})?",
        ],
        "district": [
            r"\bmy district\b(?: is\b)?",
            r"\bdistrict is\b",
            rf"{_START}मेरा (?:ज़िला|जिला){_END}(?: है{_END})?",
            rf"{_START}माझा जिल्हा{_END}(?: आहे{_END})?",
        ],
        "pincode": [
            r"\bpin ?code(?: number)?\b(?: is\b)?",
            r"\bpin is\b",
            rf"{_START}पिन ?कोड(?: (?:नंबर|क्रमांक))?{_END}",
        ],
        "occupation": [
            r"\bmy (?:occupation|profession|job)\b(?: is\b)?",
            r"\bi work as\b(?: an?\b)?",
            rf"{_START}मेरा (?:व्यवसाय|पेशा){_END}(?: है{_END})?",
            rf"{_START}माझा व्यवसाय{_END}(?: आहे{_END})?",
        ],
        "income_sources": [
            r"\b(?:my )?(?:main )?sources? of income\b(?: is\b| are\b)?",
            r"\b(?:my )?income sources?\b(?: is\b| are\b)?",
            rf"{_START}(?:आय|आमदनी) (?:का|के) (?:मुख्य )?स्रोत{_END}(?: (?:है|हैं){_END})?",
            rf"{_START}उत्पन्नाचा (?:मुख्य )?स्रोत{_END}(?: आहे{_END})?",
        ],
        "annual_family_income": [
            r"\b(?:my |our )?(?:annual |yearly )?(?:family(?:'s)? )?(?:annual |yearly )?income\b(?: is\b)?",
            r"\b(?:i|we) earn\b",
            rf"{_START}(?:सालाना|वार्षिक) (?:पारिवारिक )?(?:आय|आमदनी|कमाई|इनकम){_END}",
            rf"{_START}(?:मेरी|हमारी) (?:पारिवारिक )?(?:आय|आमदनी|कमाई){_END}",
            rf"(?:{_START}वार्षिक )?{_START}उत्पन्न{_END}",
        ],
        "place_of_birth": [
            r"\bmy (?:place of birth|birth ?place)\b(?: is\b)?",
            rf"{_START}जन्म (?:स्थान|ठिकाण){_END}",
        ],
        "purpose": [
            r"\bi need (?:it|this|the certificate) for\b",
            r"\b(?:the )?purpose is\b",
        ],
        "family_member_names": [
            r"\b(?:my )?(?:family members(?:'s)? names?|names of (?:my |the )?family members|family members) (?:are|is)\b",
            rf"(?:{_START}मेरे )?(?:{_START}परिवार के )?{_START}सदस्यों के नाम{_END}(?: हैं{_END})?",
            rf"(?:{_START}माझ्या )?(?:{_START}कुटुंबातील )?{_START}सदस्यांची नावे{_END}(?: आहेत{_END})?",
        ],
    }.items()
    for pattern in patterns
]

# Corrections phrased without "my X is": "change my address to Mumbai", "no, address is Mumbai".
_CORRECTABLE = {
    "full_name": "name|full name",
    "date_of_birth": "date of birth|birth date",
    "address": "address",
    "district": "district",
    "pincode": "pin ?code",
    "mobile": "mobile number|phone number|mobile",
    "annual_family_income": "annual income|family income|income",
    "occupation": "occupation",
    "family_members_count": "number of members|family members count",
    "family_member_names": "member names|family names",
}
_TRIGGERS += [
    (field_id, _compile(pattern))
    for field_id, names in _CORRECTABLE.items()
    for pattern in (
        rf"\b(?:change|correct|update)(?: my| the)? (?:{names}) (?:to|as)\b",
        rf"\b(?:my|the) (?:{names}) should be\b",
        rf"^(?:no,? )?(?:the )?(?:{names}) is\b",
    )
]

# Statements where the value sits inside the sentence. Earlier entries win.
_CIRCUMFIX = [
    (field_id, _compile(pattern))
    for field_id, pattern in [
        ("date_of_birth", rf"(?:{_START}(?:मेरा|माझा) )?{_START}जन्म (?P<v>[^।!?]{{4,30}}?) (?:को|रोजी) (?:हुआ|झाला){_END}"),
        ("place_of_birth", rf"(?:{_START}मेरा )?{_START}जन्म (?P<v>[^।!?\d०-९]+?) (?:में|मे) हुआ(?: था)?{_END}"),
        ("place_of_birth", rf"(?:{_START}माझा )?{_START}जन्म (?P<v>[^।!?\d०-९]+?) (?:(?:येथे|इथे) )?झाला{_END}"),
        ("place_of_birth", r"\bi was born (?:in|at) (?P<v>[^\d.,!?;]+?)(?=$|[.,!?;]| and\b)"),
        ("address", rf"{_START}(?:मैं|मै|हम) (?P<v>[^।!?]+?) (?:में|मे|पर) (?:रहता|रहती|रहते){_END}(?: (?:हूँ|हूं|हैं|है){_END})?"),
        ("address", rf"{_START}(?:मैं|मै) (?P<v>[^।!?]+?) (?:का रहने वाला|की रहने वाली|का निवासी){_END}(?: (?:हूँ|हूं){_END})?"),
        ("address", rf"{_START}(?:मी|आम्ही) (?P<v>[^।!?]+?)(?: ?(?:मध्ये|येथे|इथे))? (?:राहतो|राहते|राहतात|राहतोय|राहतेय|राहत आहे){_END}(?: आहे{_END})?"),
        ("address", r"\bmain (?P<v>[^.!?]+?) (?:mein|me) (?:rehta|rehti|rahta|rahti)\b(?: (?:hoon|hun|hu)\b)?"),
        ("occupation", rf"{_START}(?:मैं|मै) (?P<v>[^।!?]+?) का काम (?:करता|करती) (?:हूँ|हूं){_END}"),
        ("occupation", rf"{_START}मी (?P<v>[^।!?]+?) (?:म्हणून )?काम (?:करतो|करते){_END}"),
    ]
]

# Short self-descriptions. Checked on their own so they can share a sentence with an address.
_OCCUPATION_WORDS = [
    _compile(pattern)
    for pattern in [
        rf"{_START}(?:मैं|मै) (?P<v>किसान|शिक्षक|मजदूर|मज़दूर|दुकानदार|ड्राइवर|छात्र|छात्रा|गृहिणी|दर्जी) (?:हूँ|हूं){_END}",
        rf"{_START}मी (?:एक )?(?P<v>शेतकरी|शिक्षक|शिक्षिका|मजूर|दुकानदार|चालक|विद्यार्थी|विद्यार्थिनी|गृहिणी|शिंपी) आहे{_END}",
        r"i(?: am|'m) an? (?P<v>farmer|teacher|driver|shopkeeper|labou?rer|student|engineer|doctor|tailor|carpenter|"
        r"electrician|plumber|nurse|clerk|business ?(?:man|woman)|government employee|homemaker|housewife)",
    ]
]

_YEARS = [
    _compile(r"\bfor (?:the (?:last|past) )?(?P<v>\d{1,3}) years?\b(?! old)"),
    _compile(r"\b(?P<v>\d{1,3}) years? (?=here\b|in\b)"),
    _compile(r"(?<!\d)(?P<v>\d{1,3}) ?(?:साल|सालों|वर्ष|वर्षों|बरस) से" + _END),
    _compile(r"(?<!\d)(?P<v>\d{1,3}) ?(?:वर्षांपासून|वर्षापासून|वर्षे पासून|वर्षं|वर्षे)" + _END),
]
_YEARS_PHRASE = _compile(
    r"(?:^(?:(?:पिछले|गेल्या) )?\d{1,3} ?(?:साल|सालों|वर्ष|वर्षों|बरस|वर्षांपासून|वर्षापासून|वर्षे|वर्षं)(?: (?:से|पासून))? )"
    r"|(?: (?:for (?:the (?:last|past) )?\d{1,3} years?|since \d{4})\b.*$)"
)
_OWN_NAME = _compile(
    r"\bmy (?:full |complete )?name\b|\bi am called\b|^myself\b|मेरा|माझे|माझं|\bmer[ae]a? naam\b|"
    r"\b(?:maza|majha|majhe|maze)\b|\b(?:change|correct|update)\b"
)
_MONTHLY = _compile(r"\b(?:per month|a month|monthly|every month)\b|महीना|महीने|हर माह|मासिक|महिना|महिन्याला|दरमहा")

_COUNT = [
    _compile(pattern)
    for pattern in [
        r"\b(?:we are|there are|we have|family has|family of) (?P<v>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\b(?! years?)",
        r"(?<![\d.,])(?P<v>\d{1,2}) (?:family )?(?:members?|people|persons)\b",
        rf"(?P<v>(?<!\d)\d{{1,2}}|दो|तीन|चार|पांच|पाँच|छह|सात|आठ|नौ|दस) (?:सदस्य|लोग){_END}",
        rf"(?P<v>(?<!\d)\d{{1,2}}|दोन|तीन|चार|पाच|सहा|सात|आठ|नऊ|दहा) (?:सदस्य|जण|माणसे|व्यक्ती){_END}",
    ]
]

_NAME_FIELDS = {"full_name", "guardian_name"}
_ADDRESS_FIELDS = {"address", "previous_address", "family_member_names"}
# Someone asking for time or a repeat is not answering.
_PAUSE = {
    normalize.text_key(w)
    for w in "wait minute moment hold repeat again sorry hmm um uh रुको रुकिए रुकें मिनट थांबा थांब मिनिट पुन्हा".split()
}
# While two values are on the table, only a plain value may count as a third one.
_CHATTER = _PAUSE | {
    normalize.text_key(w)
    for w in (
        "i you me we it this that what which why how both neither either same understand hear not okay ok maybe "
        "think sure मुझे मैं आप दोनों कोई क्या कौन समझ सुनाई शायद मला मी तुम्ही दोन्ही काय कोणता समजले ऐकू कदाचित"
    ).split()
}
_DECIDING = ("yes", "no", "choose_current", "choose_proposed", "later")
_TRAILING = set(
    "and but or also और आणि व तथा पर लेकिन पण है हैं आहे आहेत होता hai ahe aahe hoon हूँ हूं जी ji please सर sir".split()
)
_NON_ANSWERS = {
    normalize.text_key(w)
    for w in [
        "yes", "no", "ok", "okay", "hello", "hi", "hey", "thanks", "thank you", "skip", "help", "what", "none",
        "next", "repeat", "namaste", "नमस्ते", "नमस्कार", "हाँ", "हां", "नहीं", "जी", "ठीक है", "धन्यवाद", "हो",
        "होय", "नाही", "बरं", "ठीक आहे",
    ]
}
_NOT_AN_ANSWER = _compile(
    r"\?\s*$|\b(?:don'?t know|do not know|not sure|no idea|i want|want to|apply|certificate)\b"
    r"|^(?:what|why|how|when|where|can you|please tell)\b"
    r"|पता नहीं|मालूम नहीं|नहीं पता|माहित नाही|माहीत नाही|प्रमाणपत्र|दाखला|चाहिए|पाहिजे|^(?:क्या|क्यों|कैसे|काय|कसे) "
)
_LEAD_IN = _compile(
    "^(?:(?:hello|hi|namaste|yes|नमस्ते|नमस्कार|जी|हाँ|हां|हो|होय)(?![A-Za-zऀ-ॿ])[\\s,.!]*)?"
    r"(?:(?:it is|it's|its|this is|that is|i am|i'm|myself|(?:his|her|their|the) name(?:'s| is)"
    r"|(?:उनका|उनके|उसका) नाम|(?:त्यांचे|त्यांचं|त्याचे|तिचे) नाव) |(?:यह|ये|मैं|मै|मी) )?"
)


@dataclass
class _Match:
    field_id: str
    start: int
    end: int
    value_span: tuple[int, int] | None = None


def _strip_edges(value: str) -> str:
    value = value.strip(" \t\n,:;–—-.।")
    while True:
        words = value.split()
        if words and words[-1].strip(",.।").casefold() in _TRAILING:
            value = " ".join(words[:-1]).strip(" ,:;–—-.।")
            continue
        return value


def _clean_text(field_id: str, segment: str) -> str:
    value = segment.strip(" \t\n,:;–—-")
    value = re.sub(r"^(?:is|are|was|है|आहे)(?:\s+|$)", "", value, flags=re.IGNORECASE)
    value = re.split(r"[।॥?!\n;]", value, maxsplit=1)[0]
    if field_id in _ADDRESS_FIELDS:
        value = re.split(
            r"\s(?:and (?:i|my)\b|but\b|और (?:मैं|मेरा|मेरी|मेरे)|आणि (?:मी|माझ))", value, maxsplit=1, flags=re.IGNORECASE
        )[0]
        value = re.split(r"(?<=\w{4})\.\s+(?=I\b|My\b|मैं|मेर|मी|माझ)", value, maxsplit=1)[0]
        value = _YEARS_PHRASE.sub("", value.strip())
    else:
        # A full stop ends the value unless it follows an initial ("A. K. Sharma").
        value = re.split(r"(?<=[^\s.]{3})[.]\s", value, maxsplit=1)[0]
        if field_id != "income_sources" and field_id != "purpose":
            value = re.split(r",|\s(?:and|but|और|आणि|लेकिन|पण)\s", value, maxsplit=1, flags=re.IGNORECASE)[0]
    value = _strip_edges(value)
    if field_id == "occupation":
        value = re.sub(r"^(?:an?)\s+", "", value, flags=re.IGNORECASE)
    if field_id == "district":
        value = re.sub(r"\s*(?:district|ज़िला|जिला|ज़िले में|जिल्हा)$", "", value, flags=re.IGNORECASE)
    return value


def _plausible(field_id: str, value: str) -> bool:
    if not value or not value.replace(PLACEHOLDER, "").strip(" ,.-"):
        return False
    words = value.split()
    if set(normalize.text_key(value).split()) & _PAUSE:
        return False
    if field_id == "family_member_names":
        return any(ch.isalpha() for ch in value)
    if field_id in _NAME_FIELDS:
        return len(words) <= 6 and not re.search(r"\d", value)
    if field_id in ("district", "place_of_birth", "occupation"):
        return len(words) <= 8
    return True


def _typed_value(field_type: str, segment: str) -> str | None:
    finder = {
        "date": normalize.find_date,
        "number": normalize.find_amount,
        "phone": normalize.find_phone,
        "pincode": normalize.find_pincode,
    }[field_type]
    return finder(segment)


def _find_statements(text: str) -> list[_Match]:
    accepted: list[_Match] = []

    def free(start: int, end: int) -> bool:
        return all(end <= m.start or start >= m.end for m in accepted)

    for field_id, pattern in _CIRCUMFIX:
        for found in pattern.finditer(text):
            if free(*found.span()):
                accepted.append(_Match(field_id, found.start(), found.end(), found.span("v")))
    candidates = [
        _Match(field_id, found.start(), found.end())
        for field_id, pattern in _TRIGGERS
        for found in pattern.finditer(text)
    ]
    for match in sorted(candidates, key=lambda m: (m.start, -(m.end - m.start))):
        if free(match.start, match.end):
            accepted.append(match)
    return sorted(accepted, key=lambda m: m.start)


class RuleExtractor:
    provider = "rules"
    model = None

    def __init__(self, note: str | None = None):
        self.note = note

    def extract(
        self, message: str, language: str, pending_field_id: str | None, service: dict, stage: str = "collecting"
    ) -> Extraction:
        specs = services.field_specs(service)
        intent = intents.detect(message)
        fields = accept_fields(self._read(message, pending_field_id, specs, stage, intent), specs)
        if intent not in _DECIDING[:4]:
            intent = "answer" if fields else "unclear"
        return Extraction(fields=fields, intent=intent, engine="rules", note=self.note)

    def _read(
        self, message: str, pending_field_id: str | None, specs: dict, stage: str, intent: str | None
    ) -> dict[str, str]:
        original = " ".join(normalize.nfc(message).replace("’", "'").split())
        text = normalize.ascii_digits(original)  # same length, so offsets match `original`
        statements = _find_statements(original)
        found: dict[str, str] = {}
        remaining = list(text)

        def consume(start: int, end: int) -> None:
            remaining[start:end] = " " * (end - start)

        for index, match in enumerate(statements):
            spec = specs.get(match.field_id)
            if match.value_span:
                start, end = match.value_span
            else:
                start = match.end
                end = statements[index + 1].start if index + 1 < len(statements) else len(original)
            consume(match.start, match.end)
            if spec is None or match.field_id in found:
                continue
            segment = original[start:end]
            if spec["type"] in ("text", "textarea"):
                if match.value_span:
                    # "मैं किसान हूँ और पुणे में रहता हूँ": keep what follows the earlier clause.
                    segment = re.split(r"(?<!\S)(?:और|आणि|हूँ|हूं|आहे)(?!\S)", segment)[-1]
                value = _clean_text(match.field_id, segment)
                if _plausible(match.field_id, value):
                    found[match.field_id] = value
                    offset = original.find(value, start)
                    if offset >= 0:
                        consume(offset, offset + len(value))
            else:
                if match.field_id == "annual_family_income" and _MONTHLY.search(original):
                    continue
                value = _typed_value(spec["type"], segment)
                if value:
                    found[match.field_id] = value
                    consume(start, end)

        if "years_of_residence" in specs:
            for pattern in _YEARS:
                years = pattern.search(text)
                if years:
                    found["years_of_residence"] = years.group("v")
                    consume(*years.span())
                    break

        if "occupation" in specs and "occupation" not in found:
            for pattern in _OCCUPATION_WORDS:
                occupation = pattern.search(original)
                if occupation:
                    found["occupation"] = occupation.group("v")
                    consume(*occupation.span())
                    break

        if "family_members_count" in specs and "family_members_count" not in found:
            for pattern in _COUNT:
                members = pattern.search(original)
                count = normalize.find_count(members.group("v")) if members else None
                if count:
                    found["family_members_count"] = count
                    consume(*members.span())
                    break

        # Asked for a relative's name, "the name is X" means the relative, not the applicant.
        if pending_field_id == "guardian_name" and "full_name" in found and "guardian_name" not in found:
            if not _OWN_NAME.search(original):
                found["guardian_name"] = found.pop("full_name")

        spec = specs.get(pending_field_id)
        if not spec or pending_field_id in found or intent in _DECIDING:
            return found
        value = None
        if stage == "resolving":
            if not statements and not found:
                value = self._third_value(pending_field_id, spec["type"], original)
        elif stage == "collecting":
            if pending_field_id == "family_members_count":
                value = normalize.find_count("".join(remaining))
            elif spec["type"] in ("text", "textarea"):
                value = None if statements or found else self._bare_answer(pending_field_id, original)
            elif not (pending_field_id == "annual_family_income" and _MONTHLY.search(original)):
                value = _typed_value(spec["type"], "".join(remaining))
        if value:
            found[pending_field_id] = value
        return found

    def _third_value(self, field_id: str, field_type: str, message: str) -> str | None:
        """A bare reply to "which is correct?" that is itself the correct value."""
        if _NOT_AN_ANSWER.search(message):
            return None
        stripped = _strip_edges(_LEAD_IN.sub("", message, count=1))
        if field_id == "family_members_count":
            return normalize.find_count(stripped) if len(stripped.split()) <= 3 else None
        if field_type not in ("text", "textarea"):
            value, error = validate_value(field_type, stripped, field_id)
            return value if error is None else None
        value = self._bare_answer(field_id, message)
        if value is None or set(normalize.text_key(value).split()) & _CHATTER:
            return None
        return value

    @staticmethod
    def _bare_answer(field_id: str, message: str) -> str | None:
        if _NOT_AN_ANSWER.search(message) or normalize.text_key(message) in _NON_ANSWERS:
            return None
        value = _LEAD_IN.sub("", message, count=1)
        if field_id == "occupation":
            value = re.sub(r"^(?:i work as|working as|work as)\s+", "", value, flags=re.IGNORECASE)
            value = re.sub(r"\s(?:का काम (?:करता|करती) (?:हूँ|हूं)|(?:म्हणून )?काम (?:करतो|करते))[।.]?$", "", value)
        if field_id in ("address", "place_of_birth"):
            value = re.sub(r"^(?:in|at) ", "", value, flags=re.IGNORECASE)
        value = _clean_text(field_id, value)
        if normalize.text_key(value) in _NON_ANSWERS or not _plausible(field_id, value):
            return None
        return value
