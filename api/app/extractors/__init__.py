"""Understanding the citizen's message: Groq when configured, rules otherwise and as fallback."""
from __future__ import annotations

from ..config import Settings
from .base import Extraction, Extractor, accept_fields
from .groq import GroqExtractor
from .rules import RuleExtractor

__all__ = ["Extraction", "Extractor", "GroqExtractor", "RuleExtractor", "accept_fields", "build_extractor"]


def build_extractor(settings: Settings) -> Extractor:
    if settings.groq_api_key:
        return GroqExtractor(settings.groq_api_key, settings.groq_model, fallback=RuleExtractor())
    return RuleExtractor(note="Groq is not configured; used the rule-based extractor.")
