"""Text preparation for IndicF5, which is reported to skip numerals
(huggingface.co/ai4bharat/IndicF5/discussions/44). A citizen must hear every digit that is
read back for confirmation, so digits are spelled out one at a time.
"""
from __future__ import annotations

import re

DIGIT_WORDS = {
    "hi": ("शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"),
    "mr": ("शून्य", "एक", "दोन", "तीन", "चार", "पाच", "सहा", "सात", "आठ", "नऊ"),
}


def spell_digits(text: str, language: str) -> str:
    words = DIGIT_WORDS[language]
    text = re.sub(r"(?<=\d),(?=\d)", "", text)  # 2,40,000 -> 240000
    text = re.sub(r"(?<=\d)[-/](?=\d)", ", ", text)  # a pause inside dates
    # \d and int() also handle Devanagari digits.
    text = re.sub(r"\d", lambda m: f" {words[int(m.group())]} ", text)
    text = re.sub(r"\s+", " ", text)
    return re.sub(r" (?=[,.?!;:।])", "", text).strip()
