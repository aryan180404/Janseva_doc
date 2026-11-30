"""Canonical forms: dates YYYY-MM-DD, numbers plain digits, phone 10 digits, pincode 6 digits.

``find_*`` pulls a value out of a sentence; ``parse_*`` requires the whole string to be one.
Digit translation is one character to one character, so match offsets stay valid in the
original text.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

_DIGITS = str.maketrans("०१२३४५६७८९’‘", "0123456789''")


def ascii_digits(text: str) -> str:
    return text.translate(_DIGITS)


def nfc(text: str) -> str:
    """Nukta letters have two encodings; tables and input are both folded to one."""
    return unicodedata.normalize("NFC", text)


def _prepare(text: str) -> str:
    return ascii_digits(nfc(text))


# --- dates ---------------------------------------------------------------------------------

_MONTH_NAMES = [
    ("january", "jan", "जनवरी", "जानेवारी"),
    ("february", "feb", "फरवरी", "फ़रवरी", "फेब्रुवारी"),
    ("march", "mar", "मार्च"),
    ("april", "apr", "अप्रैल", "एप्रिल"),
    ("may", "मई", "मे"),
    ("june", "jun", "जून"),
    ("july", "jul", "जुलाई", "जुलै"),
    ("august", "aug", "अगस्त", "ऑगस्ट", "आगस्ट"),
    ("september", "sept", "sep", "सितंबर", "सितम्बर", "सप्टेंबर"),
    ("october", "oct", "अक्टूबर", "अक्तूबर", "ऑक्टोबर"),
    ("november", "nov", "नवंबर", "नवम्बर", "नोव्हेंबर"),
    ("december", "dec", "दिसंबर", "दिसम्बर", "डिसेंबर"),
]
_MONTHS = {nfc(name): number for number, names in enumerate(_MONTH_NAMES, 1) for name in names}
_MONTH_RE = "(?:" + "|".join(sorted(map(re.escape, _MONTHS), key=len, reverse=True)) + ")"

_DATE_PATTERNS = [
    re.compile(r"(?<!\d)(?P<y>(?:19|20)\d{2})[-/.](?P<m>\d{1,2})[-/.](?P<d>\d{1,2})(?!\d)"),
    re.compile(r"(?<!\d)(?P<d>\d{1,2})\s*[-/.]\s*(?P<m>\d{1,2})\s*[-/.]\s*(?P<y>\d{4})(?!\d)"),
    re.compile(r"(?<!\d)(?P<d>\d{1,2})\s+(?P<m>\d{1,2})\s+(?P<y>(?:19|20)\d{2})(?!\d)"),
    re.compile(
        rf"(?<!\d)(?P<d>\d{{1,2}})(?:\s*(?:st|nd|rd|th))?(?:\s+of)?[\s\-.,]*(?P<mn>{_MONTH_RE})"
        rf"[\s\-.,]*(?P<y>\d{{4}})(?!\d)",
        re.IGNORECASE,
    ),
    re.compile(
        rf"(?<![A-Za-z])(?P<mn>{_MONTH_RE})[\s\-.]*(?P<d>\d{{1,2}})(?:\s*(?:st|nd|rd|th))?[\s\-.,]+"
        rf"(?P<y>\d{{4}})(?!\d)",
        re.IGNORECASE,
    ),
]


def _to_date(match: re.Match) -> str | None:
    groups = match.groupdict()
    month = _MONTHS[groups["mn"].lower()] if groups.get("mn") else int(groups["m"])
    try:
        value = date(int(groups["y"]), month, int(groups["d"]))
    except ValueError:
        return None
    if value.year < 1900 or value > date.today():
        return None
    return value.isoformat()


def find_date(text: str) -> str | None:
    text = _prepare(text)
    for pattern in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            result = _to_date(match)
            if result:
                return result
    return None


def parse_date(text: str) -> str | None:
    text = _prepare(text).strip().rstrip(".,।")
    for pattern in _DATE_PATTERNS:
        match = pattern.fullmatch(text)
        if match:
            return _to_date(match)
    return None


# --- amounts and counts --------------------------------------------------------------------

_MULTIPLIERS = {
    "crore": 10_000_000, "crores": 10_000_000, "करोड़": 10_000_000, "करोड": 10_000_000, "कोटी": 10_000_000,
    "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000, "लाख": 100_000,
    "thousand": 1000, "k": 1000, "हजार": 1000, "हज़ार": 1000,
    "hundred": 100, "सौ": 100, "शंभर": 100,
}
_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "एक": "1", "दो": "2", "दोन": "2", "तीन": "3", "चार": "4",
    "पांच": "5", "पाँच": "5", "पाच": "5", "छह": "6", "सहा": "6", "सात": "7", "आठ": "8", "नौ": "9",
    "नऊ": "9", "दस": "10", "दहा": "10", "डेढ़": "1.5", "डेढ": "1.5", "दीड": "1.5",
    "ढाई": "2.5", "अढ़ाई": "2.5", "अडीच": "2.5",
    "बीस": "20", "वीस": "20", "पच्चीस": "25", "पंचवीस": "25", "तीस": "30", "चालीस": "40", "चाळीस": "40",
    "पचास": "50", "पन्नास": "50", "साठ": "60", "सत्तर": "70", "पचहत्तर": "75", "पंच्याहत्तर": "75",
    "अस्सी": "80", "ऐंशी": "80", "नब्बे": "90", "नव्वद": "90", "twenty": "20", "thirty": "30",
    "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
}
# Devanagari matras are not "word" characters to \b, so boundaries are spelled out.
_WORD_CHAR = "A-Za-zऀ-ॣॱ-ॿ"
_MULTIPLIERS = {nfc(k): v for k, v in _MULTIPLIERS.items()}
_NUMBER_WORDS = {nfc(k): v for k, v in _NUMBER_WORDS.items()}
_MULT_RE = "(?:" + "|".join(sorted(map(re.escape, _MULTIPLIERS), key=len, reverse=True)) + ")"
_NUM = r"\d+(?:,\d+)*(?:\.\d+)?"
_TERM = rf"(?<![\d.,]){_NUM}(?:\s*{_MULT_RE}(?![{_WORD_CHAR}]))*"
_EXPRESSION = re.compile(rf"{_TERM}(?:\s*(?:,|and|और|आणि)?\s*{_TERM})*", re.IGNORECASE)
_TERM_PARTS = re.compile(rf"({_NUM})((?:\s*{_MULT_RE}(?![{_WORD_CHAR}]))*)", re.IGNORECASE)
_CURRENCY = re.compile(
    rf"₹|/-|(?<![{_WORD_CHAR}])(?:rs\.?|inr|rupees?|रुपये|रुपए|रुपया|रुपयांचे|रु\.?)(?![{_WORD_CHAR}])",
    re.IGNORECASE,
)


def _replace_number_words(text: str) -> str:
    """Only before a multiplier ("दो लाख"), so ordinary words are left alone."""
    words = "|".join(sorted(map(re.escape, _NUMBER_WORDS), key=len, reverse=True))
    pattern = re.compile(
        rf"(?<![{_WORD_CHAR}])({words})(?=\s+{_MULT_RE}(?![{_WORD_CHAR}]))", re.IGNORECASE
    )
    return pattern.sub(lambda m: _NUMBER_WORDS[m.group(1).lower()], text)


def _prepare_amount(text: str) -> str:
    return _CURRENCY.sub(" ", _replace_number_words(_prepare(text)))


def _expression_value(expression: str) -> Decimal | None:
    terms = _TERM_PARTS.findall(expression)
    total = Decimal(0)
    previous_scale = None
    for number, multipliers in terms:
        try:
            value = Decimal(number.replace(",", ""))
        except InvalidOperation:
            return None
        scale = 1
        for word in re.findall(_MULT_RE, multipliers, re.IGNORECASE):
            scale *= _MULTIPLIERS[word.lower()]
        # "2 lakh 50 thousand" adds up; two unrelated numbers do not.
        if previous_scale is not None and scale >= previous_scale:
            return None
        previous_scale = scale
        total += value * scale
    return total


def _plain_integer(value: Decimal | None) -> str | None:
    if value is None or value != value.to_integral_value() or value > Decimal(10**11):
        return None
    return str(int(value))


def parse_number(text: str) -> str | None:
    prepared = _prepare_amount(text).strip().rstrip(".,।").strip()
    if not _EXPRESSION.fullmatch(prepared):
        return None
    return _plain_integer(_expression_value(prepared))


def find_amount(text: str) -> str | None:
    """The single amount in a sentence. Amounts with ₹ or lakh/thousand win; ties give None."""
    original = _replace_number_words(_prepare(text))
    prepared = _CURRENCY.sub(" \x00 ", original)
    strong: list[str] = []
    plain: list[str] = []
    for match in _EXPRESSION.finditer(prepared):
        before = prepared[: match.start()].rstrip()
        after = prepared[match.end() :].lstrip()
        # Parts of a date or code ("15-08-1998") are not amounts.
        glued = prepared[match.start() - 1] if match.start() else ""
        if glued in ("-", "/") or before.endswith("-") or re.match(r"[-/]\s?\d", after):
            continue
        value = _plain_integer(_expression_value(match.group()))
        if value is None:
            continue
        marked = (
            before.endswith("\x00")
            or after.startswith("\x00")
            or re.search(_MULT_RE + rf"(?![{_WORD_CHAR}])", match.group(), re.IGNORECASE)
        )
        (strong if marked else plain).append(value)
    # A multiplier left over ("forty-five thousand") means part of the amount was not understood.
    leftover = _EXPRESSION.sub(" ", prepared)
    if re.search(rf"(?<![{_WORD_CHAR}])(?!k(?![{_WORD_CHAR}])){_MULT_RE}(?![{_WORD_CHAR}])", leftover, re.IGNORECASE):
        return None
    for candidates in (strong, plain):
        if candidates:
            return candidates[0] if len(set(candidates)) == 1 else None
    return None


_COUNT_WORDS = {
    nfc(word): value
    for value, words in enumerate(
        [
            ("one", "एक"), ("two", "दो", "दोन"), ("three", "तीन"), ("four", "चार"),
            ("five", "पांच", "पाँच", "पाच"), ("six", "छह", "छः", "सहा"), ("seven", "सात"), ("eight", "आठ"),
            ("nine", "नौ", "नऊ"), ("ten", "दस", "दहा"), ("eleven", "ग्यारह", "अकरा"), ("twelve", "बारह", "बारा"),
        ],
        1,
    )
    for word in words
}


def find_count(text: str) -> str | None:
    """The single whole number in a short answer about how many people there are."""
    text = _prepare(text).lower()
    numbers = re.findall(r"(?<![\d.,-])\d{1,3}(?![\d.,-]\d)(?!\d)", text)
    words = [str(_COUNT_WORDS[w]) for w in re.split(r"[\s,.!।]+", text) if w in _COUNT_WORDS]
    found = set(numbers) or set(words)
    return found.pop() if len(found) == 1 else None


# --- phone and pincode ---------------------------------------------------------------------

_PHONE_FIND = re.compile(r"(?<![\d+])(?:\+?91[\s\-]?|0)?[6-9](?:[\s\-]?\d){9}(?!\d)")


def parse_phone(text: str) -> str | None:
    cleaned = re.sub(r"[\s\-().]", "", ascii_digits(text))
    match = re.fullmatch(r"(?:\+91|91|0)?([6-9]\d{9})", cleaned)
    return match.group(1) if match else None


def find_phone(text: str) -> str | None:
    match = _PHONE_FIND.search(ascii_digits(text))
    return parse_phone(match.group()) if match else None


def parse_pincode(text: str) -> str | None:
    cleaned = re.sub(r"[\s\-]", "", ascii_digits(text)).rstrip(".,।")
    return cleaned if re.fullmatch(r"[1-9]\d{5}", cleaned) else None


def find_pincode(text: str) -> str | None:
    match = re.search(r"(?<!\d)[1-9]\d{2}\s?\d{3}(?!\d)", ascii_digits(text))
    return parse_pincode(match.group()) if match else None


# --- comparison ----------------------------------------------------------------------------

def text_key(value: str) -> str:
    """Case, spacing and punctuation insensitive. Combining marks (matras) are kept."""
    text = unicodedata.normalize("NFC", ascii_digits(value)).casefold()
    cleaned = "".join(
        " " if unicodedata.category(ch)[0] in "PZSC" else ch for ch in text
    )
    return " ".join(cleaned.split())
