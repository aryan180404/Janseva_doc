"""One conversation turn, for every stage. The extractor only interprets; this code decides.

Rules that must hold:
- nothing is confirmed or resolved on an empty or unclear reply;
- a yes or a first/second only counts if the citizen was asked exactly that question;
- a reply that also corrects a value never confirms in the same turn.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from fastapi import HTTPException

from . import aadhaar, corrections, family, intents, merge, natural, normalize, services, stages
from .extractors import Extraction, Extractor
from .messages import t
from .normalize import nfc, text_key
from .values import clean_text, comparison_key, validate_value
from .workspace import Application, Workspace, now, stamp

MAX_MESSAGE = 2000
MAX_ACKNOWLEDGEMENT = 120
CONFIDENCE = {"groq": 0.8, "rules": 0.7}
CHOICES = ("choose_current", "choose_proposed")

# An acknowledgement from the model must not claim anything about the application's state.
_ACK_BLOCKED = re.compile(
    nfc(r"confirm|submi|eligib|approv|reject|verif|accept|पुष्टि|पुष्टी|जमा|पात्र|मंज़ूर|मंजूर|सत्याप|पडताळ|सादर|स्वीकार"),
    re.IGNORECASE,
)

# Words a citizen may use to name the detail they want to change.
_FIELD_NAMES = {
    "full_name": ["name", "my name", "नाम", "नाव"],
    "guardian_name": ["father", "husband", "father's name", "husband's name", "पिता", "पति", "वडील", "वडिलांचे नाव", "पतीचे नाव"],
    "date_of_birth": ["date of birth", "birth date", "birthday", "जन्म तारीख", "जन्मतारीख", "जन्म तिथि"],
    "place_of_birth": ["place of birth", "birth place", "जन्म स्थान", "जन्म ठिकाण"],
    "mobile": ["mobile", "mobile number", "phone", "phone number", "मोबाइल", "मोबाईल", "फोन"],
    "address": ["address", "पता", "पत्ता"],
    "previous_address": ["previous address", "old address", "पिछला पता", "आधीचा पत्ता"],
    "district": ["district", "ज़िला", "जिला", "जिल्हा"],
    "pincode": ["pin code", "pincode", "pin", "पिन", "पिन कोड", "पिनकोड"],
    "occupation": ["occupation", "व्यवसाय"],
    "income_sources": ["sources of income", "income source", "आय के स्रोत", "उत्पन्नाचे स्रोत"],
    "annual_family_income": ["income", "annual income", "family income", "आय", "आमदनी", "उत्पन्न"],
    "years_of_residence": ["years of residence", "निवास के वर्ष", "वास्तव्याची वर्षे"],
    "family_members_count": ["number of members", "members", "family members", "सदस्य संख्या", "सदस्यांची संख्या", "सदस्य"],
    "family_member_names": ["member names", "names of members", "family names", "सदस्यों के नाम", "सदस्यांची नावे"],
    "purpose": ["purpose", "उद्देश्य", "उद्देश"],
}


@dataclass
class _Turn:
    history: list[dict] = field(default_factory=list)
    extracted: list[str] = field(default_factory=list)
    confirmed: bool = False
    later: bool = False
    change: str | None = None  # "" asks which detail; a field id asks that question again


def _observe(application: Application, turn: _Turn, values: dict, source: str, engine: str, at: str) -> None:
    for spec in application.service["fields"]:
        value = values.get(spec["id"])
        if value is None:
            continue
        rows = merge.observe(
            application.fields[spec["id"]], value, source, at, spec["type"], confidence=CONFIDENCE[engine]
        )
        turn.history += stamp(rows, spec["id"], at)
        turn.extracted.append(spec["id"])


def _choice(
    application: Application, field_id: str, value: str | None, extraction: Extraction, message: str
) -> tuple[str | None, str | None]:
    """Which way the reply settles the open conflict: current, proposed, custom or not at all."""
    current = application.fields[field_id]
    field_type = services.field_specs(application.service)[field_id]["type"]
    if extraction.engine == "groq" and extraction.intent == "unclear":
        return None, None
    keys = {
        "current": comparison_key(current["value"], field_type),
        "proposed": comparison_key(current["proposed"]["value"], field_type),
    }
    spoken_choice = intents.detect(message)
    if spoken_choice in CHOICES:  # a bare "second" is never itself a value
        value = None
    if value is not None:
        key = comparison_key(value, field_type)
        for choice, existing in keys.items():
            if key == existing:
                return choice, None
        return "custom", value
    key = comparison_key(message, field_type)
    for choice, existing in keys.items():
        if key == existing:
            return choice, None
    if extraction.intent in CHOICES:
        return extraction.intent.removeprefix("choose_"), None
    return None, None


def _named_field(message: str, service: dict, longest: int = 5) -> str | None:
    """The field a short reply such as "address" or "पता बदलो" points at."""
    words = text_key(message).split()
    if not words or len(words) > longest:
        return None
    padded = f" {' '.join(words)} "
    best: tuple[int, str] | None = None
    for spec in service["fields"]:
        for name in [*_FIELD_NAMES.get(spec["id"], []), *spec["label"].values()]:
            key = text_key(name)
            if key and f" {key} " in padded and (best is None or len(key) > best[0]):
                best = (len(key), spec["id"])
    return best[1] if best else None


_DISTRICT_WORD = re.compile(nfc(r"\s*(?:district|ज़िला|जिला|ज़िले में|जिले में|जिल्हा)\s*$"), re.IGNORECASE)
_KEEP = {text_key(w) for w in (
    "no", "nope", "nothing", "no changes", "nothing else", "correct", "it is correct", "its correct", "that is correct",
    "नहीं", "जी नहीं", "कुछ नहीं", "सही है", "ठीक है", "बिल्कुल सही", "नाही", "काही नाही", "बरोबर", "बरोबर आहे", "ठीक आहे",
)}
_ADD = re.compile(nfc(r"\b(?:please )?add\b|जोड़ (?:दो|दीजिए)|जोड़ें|जोड़ो|जोड़िए|जोडा|जोड"), re.IGNORECASE)
_REMOVE = re.compile(nfc(r"\b(?:please )?(?:remove|delete)\b|हटा (?:दो|दीजिए)|हटाएं|हटाओ|हटाइए|काढून टाका|काढा"), re.IGNORECASE)
def _district_answer(application: Application, values: dict, pending: str | None) -> dict:
    """ "I live in Shivaji Nagar, Pune" said when asked for the district answers the district."""
    if pending == "district" and "address" in values and application.fields["address"]["value"]:
        said = values.pop("address")
        if "district" not in values:
            place = _DISTRICT_WORD.sub("", said.split(",")[-1]).strip(" .।")
            if place:
                values["district"] = place
    return values


_LEAD = re.compile(nfc(r"^(?:no|yes|नहीं|नाही|हाँ|हां|हो)[,.।\s]+"), re.IGNORECASE)


def _edit_address(current: str, message: str) -> str | None:
    """The address after "add X" or "remove X", said right after it was read out. None: not about the address."""
    text = _LEAD.sub("", nfc(message).strip(" .।!"))
    if _REMOVE.search(text):
        part = _REMOVE.sub("", text).strip(" ,.।")
        edited = re.sub(re.escape(part), "", current, flags=re.IGNORECASE) if part else current
        edited = re.sub(r"\s*,\s*(?:,\s*)+", ", ", edited).strip(" ,")
        return edited if edited and edited != current else None
    if _ADD.search(text):
        part = _ADD.sub("", text).strip(" ,.।")
        return f"{current}, {part}" if part else None
    return None


def _address_reply(workspace: Workspace, application_id: str, message: str, source: str, edited: str | None) -> dict:
    """The address was read out once. Change it if asked to, then move on; it is never read out again."""
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        had_pdf = application.state["pdf_ready"]
        history: list[dict] = []
        application.say("citizen", message)
        if edited:
            at = now()
            spec = services.field_specs(application.service)["address"]
            history = stamp(
                merge.observe(application.fields["address"], edited, source, at, spec["type"]), "address", at
            )
        application.state["address_open"] = False
        workspace.refresh(application, changed=bool(history))
        reply = f"{natural.ack(application.language, len(application.state['conversation']) // 2)} {stages.prompt(application)}"
        application.say("assistant", reply)
        application.state["asked"] = stages.signature(application)
        workspace.persist(application, history, had_pdf)
    return {
        "application": application.public(),
        "extracted": ["address"] if history else [],
        "reply": reply,
        "engine": "rules",
        "note": None,
        "end_call": False,
    }

_QUICK = {"date": normalize.find_date, "phone": normalize.find_phone, "pincode": normalize.find_pincode}


def _quick(message: str, pending: str | None, application: Application) -> Extraction | None:
    """A short reply that is plainly the number or date just asked for needs no language model."""
    spec = services.field_specs(application.service).get(pending)
    if spec is None or len(message.split()) > 8:
        return None
    if pending == family.COUNT:
        value = normalize.find_count(message) if len(message.split()) <= 3 else None
    else:
        value = _QUICK[spec["type"]](message) if spec["type"] in _QUICK else None
    if not value or validate_value(spec["type"], value, pending)[1]:
        return None
    return Extraction(fields={pending: value}, intent="answer", engine="rules")


def _apply(
    application: Application, extraction: Extraction, message: str, source: str, heard: bool, asked: str
) -> _Turn:
    """Applies one reply. A field being corrected ("change:<id>") counts as the one that was asked."""
    turn = _Turn()
    at = now()
    stage = application.stage()
    pending = application.pending_field()
    target = asked.removeprefix("change:") if asked.startswith("change:") else None
    if target and stage in ("collecting", "documents"):
        pending = target
    values = _district_answer(application, dict(extraction.fields), pending)
    values = {field_id: corrections.kept_part(field_id, value) for field_id, value in values.items()}
    swapped = corrections.swap_member(application.fields, message) if family.NAMES in application.fields else None
    if swapped:
        values = {family.NAMES: swapped}
    elif target == family.NAMES and values.get(family.NAMES):
        pass  # the whole list is being said again
    elif family.NAMES in values and corrections.about_own_name(message):
        values.pop(family.NAMES)  # the applicant's own name is being corrected
    elif pending == family.NAMES and stage == "collecting" and values.get(family.NAMES):
        # Names come one at a time; a "name" here is a member's, not the applicant's.
        values[family.NAMES] = family.add_names(application.fields, values[family.NAMES])
        values.pop("full_name", None)

    if stage == "resolving" and heard:
        value = values.pop(pending, None)
        choice, custom = _choice(application, pending, value, extraction, message)
        if choice:
            spec = services.field_specs(application.service)[pending]
            rows = merge.resolve(application.fields[pending], choice, at, spec["type"], custom, source)
            turn.history += stamp(rows, pending, at)
            turn.extracted.append(pending)
        _observe(application, turn, values, source, extraction.engine, at)

    elif stage == "review":
        if values:
            _observe(application, turn, values, source, extraction.engine, at)
        elif extraction.intent == "yes" and heard:
            application.record["status"] = "confirmed"
            turn.confirmed = True
        elif extraction.intent == "no":
            turn.change = ""
        else:
            named = _named_field(message, application.service)
            if named and (asked == "change" or intents.detect(message) is None):
                turn.change = named

    else:
        # collecting, documents, confirmed, and a conflict the citizen has not been asked about yet
        if stage in ("collecting", "documents") and corrections.wants_change(message):
            named = _named_field(message, application.service, longest=9)
            if corrections.wants_back(message) and not named:
                named = application.state.get("last_field")
            said = {key: value for key, value in values.items() if key != pending or key == named}
            if named and named not in said and not said:
                turn.change = named  # no new value yet: ask that question again
                return turn
            if named:
                values = said
        _observe(application, turn, values, source, extraction.engine, at)
        if stage == "documents" and not turn.history and intents.wants_later(message):
            turn.later = True
    _fit_members(application, turn, at)
    return turn


def _fit_members(application: Application, turn: _Turn, at: str) -> None:
    """A smaller family than the names already given: nobody can say which to drop, so ask for them again."""
    if family.COUNT not in turn.extracted or family.NAMES not in application.fields:
        return
    needed = family.names_needed(application.fields)
    field_ = application.fields[family.NAMES]
    if needed is not None and len(family.split_names(field_["value"])) > needed:
        rows = merge.manual_edit(field_, "", at, "textarea")
        turn.history += stamp(rows, family.NAMES, at)


def _acknowledgement(extraction: Extraction, language: str, turn_number: int) -> str:
    text = " ".join((extraction.acknowledgement or "").split())
    if not text or len(text) > MAX_ACKNOWLEDGEMENT or "?" in text or _ACK_BLOCKED.search(nfc(text)):
        return natural.ack(language, turn_number)
    if not text.endswith((".", "!", "।", ",")):
        # The next question is appended, so the acknowledgement must close its sentence.
        text += "।" if language == "hi" else "."
    return aadhaar.redact(text)


def _changed(application: Application, turn: _Turn) -> str | None:
    """Says what was corrected, so the citizen hears that the old answer is gone."""
    specs = services.field_specs(application.service)
    latest: dict[str, dict] = {}
    for row in turn.history:
        latest.setdefault(row["field_id"], dict(row))["new_value"] = row["new_value"]
    parts = []
    for field_id, row in latest.items():
        added = field_id == family.NAMES and (row["new_value"] or "").startswith(row["old_value"] or "")
        if row["old_value"] and row["new_value"] and row["old_value"] != row["new_value"] and not added:
            if application.fields[field_id]["status"] == "needs_confirmation":
                continue
            spec = specs[field_id]
            label = re.sub(r"\s*\(₹\)", "", spec["label"][application.language])
            value = row["new_value"] if field_id == family.NAMES else stages.spoken(row["new_value"], spec, application.language)
            parts.append(t("changed", application.language, label=label, value=value))
    return " ".join(parts) or None


def _reply(
    application: Application, turn: _Turn, extraction: Extraction, silent: bool, before: str, heard: bool,
    asked_field: str | None,
) -> tuple[str, str]:
    """Returns (reply text, what is now considered asked)."""
    language = application.language
    after = stages.signature(application)
    if silent and (application.state.get("asked") or "").startswith("change"):
        waiting = application.state["asked"]
        if waiting == "change":
            question = t("ask_change", language)
        else:
            question = natural.question(application.service["id"], services.field_specs(application.service)[waiting.removeprefix("change:")], language)
        return f"{t('not_caught', language)} {question}", waiting
    if turn.later:
        documents = services.document_types(application.service)
        missing = application.validation()["missing_documents"]
        items = ", ".join(documents[d]["label"][language] for d in missing)
        return t("later", language, items=items), after
    if turn.change == "":
        # A following "yes" must not confirm: it would answer this question, not the read-back.
        return t("ask_change", language), "change"
    if turn.change:
        spec = services.field_specs(application.service)[turn.change]
        return f"{t('sure', language)} {natural.question(application.service['id'], spec, language)}", f"change:{turn.change}"
    if turn.confirmed:
        return stages.prompt(application), after
    if turn.history:
        lead = _changed(application, turn) or _acknowledgement(extraction, language, len(application.state["conversation"]) // 2)
        return f"{lead} {stages.prompt(application)}", after

    if silent:
        lead = t("not_caught", language)
    elif extraction.clarification and asked_field and asked_field not in turn.extracted:
        lead = extraction.clarification
    elif turn.extracted:
        lead = natural.ack(language, len(application.state["conversation"]) // 2)
    else:
        lead = t("not_understood", language)
    return f"{lead} {stages.prompt(application, again=heard and after == before)}", after


def send_message(
    workspace: Workspace, extractor: Extractor, application_id: str, text: str, channel: str,
    heard_signature: str | None = None,
) -> dict:
    """``heard_signature`` is what this citizen was last asked, when that differs from the
    application's own record (WhatsApp keeps it per sender)."""
    if len(text) > MAX_MESSAGE:
        raise HTTPException(400, f"text is longer than {MAX_MESSAGE} characters")
    message = aadhaar.redact(clean_text(text))
    silent = intents.is_silent(message, channel)
    source = "voice" if channel == "voice" else "text"

    application = workspace.load(application_id)
    asked = application.state.get("asked") or ""
    if application.state.get("address_open") and not silent and application.fields["address"]["value"]:
        edited = _edit_address(application.fields["address"]["value"], message)
        if edited or text_key(message) in _KEEP:
            return _address_reply(workspace, application_id, message, source, edited)
    if silent:
        extraction = Extraction(intent="unclear", engine="rules")
    else:
        stage, pending = application.stage(), application.pending_field()
        if stage in ("review", "collecting", "documents") and asked.startswith("change:"):
            stage, pending = "collecting", asked.removeprefix("change:")
        quick = _quick(message, pending, application) if stage == "collecting" else None
        # The network call happens outside the lock.
        extraction = quick or extractor.extract(message, application.language, pending, application.service, stage)

    with workspace.locked(application_id):
        application = workspace.load(application_id)
        asked = application.state.get("asked") or ""
        before = stages.signature(application)
        heard = (asked if heard_signature is None else heard_signature) == before
        asked_field = application.pending_field()
        had_pdf = application.state["pdf_ready"]
        if silent:
            turn = _Turn()
        else:
            application.say("citizen", message)
            turn = _apply(application, extraction, message, source, heard, asked)
        workspace.refresh(application, changed=bool(turn.history))
        if turn.extracted:
            application.state["last_field"] = turn.extracted[-1]
        reply, now_asked = _reply(application, turn, extraction, silent, before, heard, asked_field)
        state = application.state
        if not silent:
            state["address_open"] = False
        if (
            source == "voice" and before.startswith("collecting") and "address" in turn.extracted
            and application.stage() != "resolving" and application.fields["address"]["value"]
            and not state.get("address_read")
        ):
            # Spoken addresses are easy to mishear: read it out once and carry straight on.
            note = t("address_note", application.language, address=application.fields["address"]["value"])
            reply, now_asked = f"{note} {stages.prompt(application)}", stages.signature(application)
            state["address_read"] = state["address_open"] = True
        application.say("assistant", reply)
        application.state["asked"] = now_asked
        if now_asked.startswith("change:"):
            application.state["pending_field_id"] = now_asked.removeprefix("change:")
        workspace.persist(application, turn.history, had_pdf)
        end_call = turn.later or application.stage() == "confirmed"

    return {
        "application": application.public(),
        "extracted": turn.extracted,
        "reply": reply,
        "engine": extraction.engine,
        "note": extraction.note,
        "end_call": end_call,
    }
