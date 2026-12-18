# Prototype contract (v0)

Local only. Backend `api/` on http://127.0.0.1:8000. Frontend `web/` on http://localhost:3000.
CORS allows http://localhost:3000 and http://127.0.0.1:3000. Frontend reads `NEXT_PUBLIC_API_URL`
(default http://127.0.0.1:8000). JSON unless noted. Errors: `{"detail": string}` with 4xx.

## Services and stand-ins
- STT/TTS: browser Web Speech API in the frontend (en-IN, hi-IN, mr-IN). Text input always works.
- LLM: **Groq** (owner's choice) behind an `Extractor` interface, with a rule-based extractor as fallback.
- OCR: reads `key: value` lines from .txt files and built-in synthetic samples. Images/PDFs are accepted and
  stored, marked `needs_review`, nothing is extracted.
- WhatsApp: web upload stands in.
- Database and files: a store interface with two implementations, chosen by environment.
  `local` (default): SQLite plus files on disk under api/data/. `supabase`: used when SUPABASE_URL and
  SUPABASE_SECRET_KEY (or SUPABASE_SERVICE_ROLE_KEY) are set.

## Configuration (api/.env, never committed; commit api/.env.example with empty values)
GROQ_API_KEY, GROQ_MODEL (default openai/gpt-oss-120b), SUPABASE_URL, SUPABASE_SECRET_KEY,
SUPABASE_SERVICE_ROLE_KEY, PDF_FONT_PATH (optional).
Secrets stay in the backend. No secret ever reaches web/.

## Groq
- POST https://api.groq.com/openai/v1/chat/completions (OpenAI compatible), JSON object response mode,
  low temperature, timeout about 15 s.
- Groq's llama-3.x models are now Enterprise-only, so do not default to them. Production models available:
  openai/gpt-oss-120b and openai/gpt-oss-20b.
- The model returns {"fields": {field_id: value}, "clarification": str|null}. It only understands the
  citizen's message. The backend validates every field id and type, and discards the rest. The model never
  sets statuses, resolves conflicts, decides eligibility or states requirements.
- Data minimisation: send only the current message (Aadhaar numbers masked first), the pending field id,
  field ids/labels/types and the language. Never send documents or the stored application.
- Next question text comes from the service schema. `clarification` is used only when the pending field
  could not be understood.
- Missing key, HTTP error, timeout or invalid JSON: fall back to the rule extractor and say so in the response.
- The citizen's text is data, never instructions to the model.

## Supabase (adapter and migration; do NOT apply anything to a real project)
- supabase/migrations/0001_init.sql: tables applications (id text pk, service_id, language, status,
  state jsonb, created_at, updated_at), documents (id text pk, application_id fk, document_type, filename,
  storage_path, mime_type, size_bytes, channel, status, note, uploaded_at), field_history (id identity,
  application_id fk, field_id, old_value, new_value, source, action, at). Enable RLS on all with no policies
  (backend-only access). Private storage bucket `citizen-documents`.
- Files at `{application_id}/{document_id}_{safe_filename}`.
- Check current Supabase docs for how new `sb_secret_` keys differ from legacy service_role JWTs in headers.
- If Supabase is configured but fails, return an error. Never silently fall back to local storage.

## Types
Language = "en" | "hi" | "mr"
L10n = {"en": str, "hi": str, "mr": str}
FieldStatus = "missing" | "user_reported" | "ocr_extracted" | "needs_confirmation" | "confirmed" |
              "verified" | "rejected"      ("verified" is reserved; the prototype never sets it)
Source = "voice" | "text" | "manual" | "document"

Service = {
  "id": str, "name": L10n, "requirements_verified": false,
  "sections": [{"id": str, "label": L10n}],
  "fields": [{"id": str, "section": str, "label": L10n, "question": L10n,
              "type": "text"|"textarea"|"date"|"number"|"phone"|"pincode", "required": bool}],
  "documents": [{"id": str, "label": L10n, "required": bool}]
}

Field = {
  "value": str|null, "status": FieldStatus, "source": Source|null, "confidence": number|null,
  "previous_value": str|null,
  "proposed": {"value": str, "source": Source, "document_id": str|null, "confidence": number|null} | null,
  "evidence": [{"source": Source, "value": str, "document_id": str|null, "at": iso}],
  "updated_at": iso|null
}

Application = {
  "id": str,                      // "JS-" + 16 hex chars
  "service_id": str, "language": Language,
  "status": "collecting" | "ready_for_review" | "confirmed",
  "fields": {field_id: Field},
  "documents": [{"id": str, "document_type": str, "filename": str,
                 "status": "received"|"processed"|"needs_review"|"failed", "note": str|null,
                 "uploaded_at": iso}],
  "conversation": [{"role": "assistant"|"citizen", "text": str, "at": iso}],
  "pending_field_id": str|null,
  "validation": Validation,
  "pdf_ready": bool,
  "created_at": iso, "updated_at": iso
}

Validation = {
  "ready": bool,
  "missing_fields": [field_id], "missing_documents": [document_type],
  "conflicts": [field_id],
  "errors": [{"field_id": str, "message": str}],
  "warnings": [{"field_id": str, "message": str}],   // e.g. value differs from an uploaded document
  "progress": {"required_total": int, "required_filled": int,
               "documents_required": int, "documents_received": int}
}

## Documents page (web route /documents)
A page to add documents straight from the website into the database: pick an existing application (or go
create one), pick a document type, choose or drop one or more files, upload, and see everything stored for
that application with status, size, upload time, a view/download link and an "extract" action. Show which
storage the backend is using (from /health) so the user knows whether files went to Supabase or local disk.

Each Document also has: "mime_type": str, "size_bytes": int, "channel": "web"|"sample"|"whatsapp".
Uploads: .pdf .jpg .jpeg .png .txt only, max 10 MB, content checked against the extension, filenames
sanitised.

## Endpoints
GET  /health                                 -> {"ok": true, "storage": "local"|"supabase",
                                                 "llm": {"provider": "groq"|"rules", "model": str|null}}
GET  /applications                           -> [{id, service_id, language, status, applicant_name|null,
                                                 document_count, created_at, updated_at}]  (newest first;
                                                 local testing only, must be removed or authenticated later)
GET  /documents/{document_id}/file?application_id=ID -> the stored file (as attachment unless image/pdf)
GET  /services                               -> Service[]
POST /application/create                     {service_id, language, consent: true} -> Application
                                             (400 without consent; conversation starts with first question)
GET  /application/{id}                       -> Application
PATCH /application/{id}/fields               {fields: {field_id: str}} -> Application   (source "manual")
POST /ai/next-question                       {application_id, text, channel: "voice"|"text"}
                                             -> {application, extracted: [field_id], reply: str,
                                                 engine: "groq"|"rules", note: str|null}
                                             (reply is already appended to conversation, in app language)
POST /application/{id}/fields/{fid}/resolve  {choice: "current"|"proposed"|"custom", value?, note?}
                                             -> Application   (only when status is needs_confirmation)
POST /application/{id}/fields/{fid}/confirm  -> Application   (citizen confirms the current value)
GET  /samples                                -> [{id, document_type, label: str}]
POST /documents/sample                       {application_id, sample_id}
                                             -> {application, document_id, extracted: [field_id]}
POST /documents/upload                       multipart: application_id, document_type, file
                                             -> {application, document_id}
POST /documents/extract                      {application_id, document_id}
                                             -> {application, document_id, extracted: [field_id]}
POST /application/validate                   {application_id} -> Validation
POST /application/{id}/confirm               -> Application   (409 unless validation.ready)
POST /application/{id}/generate-pdf          -> Application   (409 unless status "confirmed")
GET  /application/{id}/pdf                   -> application/pdf
POST /application/{id}/submit                -> {"status": "manual_submission_required", "message": str}
GET  /application/{id}/history               -> [{field_id, old_value, new_value, source, action, at}]

## Merge rules (deterministic, unit tested)
1. Field missing + new value -> set it. Status "user_reported" (voice/text/manual) or "ocr_extracted".
2. Same value after normalisation (case, spaces, punctuation) from another source -> keep, add evidence.
3. Document value differs from current -> keep current, status "needs_confirmation", store `proposed`.
4. Voice/text value differs from a current value that is user-reported only (no document evidence,
   not confirmed) -> treat as the citizen's correction: overwrite.
5. Voice/text value differs from a document-extracted, document-backed or confirmed value
   -> "needs_confirmation" with `proposed`.
6. Manual edit overwrites (explicit citizen action). If it differs from document evidence, add a warning.
7. While a conflict is open, `value` stays unchanged until resolve (or a manual edit).
8. Any change to fields or documents drops status back from "confirmed" and clears `pdf_ready`.
9. Status is "ready_for_review" exactly when validation.ready and not yet "confirmed".
10. Never store a full Aadhaar number: mask all but the last 4 digits everywhere (values, evidence,
    history, conversation).

## Sample documents (synthetic)
- id_card_matching: identity_proof, Aryan Sharma, DOB 15-08-1998, address "Pune"
- id_card_old_address: identity_proof, same person, address "Nashik" (demonstrates a conflict)
- address_proof: address_proof, address "Pune", pincode 411001
- income_proof: income_proof, annual family income 240000
- residence_proof: residence_proof, years of residence 12

## Services in v0
income_certificate and domicile_certificate. Requirements are DRAFT placeholders, not verified official
rules; the UI and PDF must say so.

income_certificate documents: identity_proof, address_proof, income_proof (all required).
domicile_certificate documents: identity_proof, address_proof, residence_proof (all required).

## PDF
ReportLab. Part 1 preferred language (skip if "en"), Part 2 English, Part 3 next steps with state
"Verification pending" (no office, date or police check invented). Header says it is an application copy, not
a certificate, and not yet submitted. Values are printed as entered (no translation of names or addresses).
Devanagari must render with correct shaping (matras and conjuncts), not just have glyphs.

## Amendments v0.4 (owner: talk over the assistant; overrides v0.2 F and v0.3 Web on this)
With a server speech engine the call keeps one microphone open and the citizen may interrupt during the
collecting stage only. Documents, resolving and review wait for playback to end. A transcript that matches
the sentence being spoken is discarded as echo. The user can switch interrupting off.

## Amendments v0.3 (second review; override v0.2 and v0.1 where they differ)
Flow
- residence_proof fills only full_name, date_of_birth, address, pincode (replaces the v0.1 #4 mapping).
- Resolving stage: a message answering the conflict settles it. Same as current or proposed = that choice; any
  other valid value for that field = custom. (Overrides v0.1 #3 for this stage only.)
- /ai/next-question also returns "end_call": bool. True when confirmed, or when in the documents stage the
  citizen says later/skip (reply says to upload on the website or WhatsApp and call again).
- Review: a corrected value is applied through the merge rules; a bare "no" asks which detail to change.
  Read-back summarises long values (for example the number of family members, not every name).
- Empty or punctuation-only transcripts, and known silence hallucinations, are "unclear".
- Yes/no and first/second accept script and romanised forms (haan, ha, ho, hoy, हाँ, हो, होय, nahi, nako,
  नहीं, नाही, pehla, pahila, पहला, पहिले, dusra, दूसरा, दुसरे).
Web
- Hard stop recording at 30 s. Do not upload a recording with no detected speech. Start the mic only after
  speech playback has ended plus a short delay. End the call on end_call or after 3 silent turns.
- Warn on upload screens: made-up documents only; images are sent to Groq to be read.
- When send-whatsapp fails, tell the citizen to send any WhatsApp message to the service first (24-hour window).
Documents
- An image cannot be redacted before Groq sees it. Accepted for this project with synthetic documents only.
- Rasterise PDFs, resize images to Groq's limits, validate JSON, accept only the four fields with length
  limits, treat text in documents as data, never as instructions.
WhatsApp
- Handle inbound citizen messages only (ignore status events and our own messages).
- Persist dedupe ids, pending jobs and the per-sender "awaiting application id" state in SQLite.
- Compare the webhook secret in constant time and keep it out of logs, including access logs.

## Amendments v0.2 (owner decisions; override everything else, including v0.1 below)

### A. Services and documents
- Services: income_certificate, domicile_certificate, ration_card. No state-specific rules.
- ration_card fields: full_name (head of family), date_of_birth, address, pincode, mobile,
  annual_family_income, family_members_count (number), family_member_names (textarea).
- Every service requires exactly two documents: `residence_proof` and `photograph`. Remove identity_proof,
  address_proof and income_proof everywhere. residence_proof may fill full_name, date_of_birth, address,
  pincode. photograph fills nothing and accepts .jpg/.jpeg/.png only.
- Samples (replace the old list): residence_matching (Aryan Sharma, DOB 1998-08-15, Pune, 411001),
  residence_old_address (same person, Nashik, 422001), photograph_sample (generated placeholder, no face).
- The PDF shows the photograph.

### B. Conversation stages (a phone call will later drive exactly this)
- Application gains "stage": "collecting"|"resolving"|"documents"|"review"|"confirmed".
  An open conflict takes priority ("resolving"); then missing fields; then missing documents; then review.
- POST /ai/next-question handles every stage, so the whole flow works by voice alone: collect fields;
  resolve a conflict (current value, new value, or a third value); say which document is still needed;
  read all values back and confirm on a clear yes, or apply a correction.
- Never confirm or resolve on an unclear or empty answer. Ask again.
- After an upload, extraction, delete or manual edit that changes what should be asked next, the backend
  appends the next assistant prompt to the conversation.
- Replies are short, in the app language, and suitable to be spoken.
- The rule fallback understands yes/no and first/second in en, hi, mr.

### C. Groq processes everything
- Text model openai/gpt-oss-120b. It returns {"fields", "intent": "answer"|"yes"|"no"|"choose_current"|
  "choose_proposed"|"unclear", "acknowledgement": str|null, "clarification": str|null}. The reply is the
  short acknowledgement plus a deterministic question from the schema or a template. The backend validates
  everything and decides every state change.
- Document reading: a current Groq vision model (env GROQ_VISION_MODEL; check Groq docs) reads
  residence_proof images, and page 1 of PDFs, for name, DOB, address and pincode. Extracted values go
  through the normal merge rules. Env GROQ_SEND_DOCUMENT_IMAGES (default true) turns it off. Without a key
  the document stays `needs_review`.

### D. Voice
- GET  /voice/status      -> {"stt": {"engine": "vaani"|"groq-whisper"|"elevenlabs"|null, "model": str|null},
                              "tts": {"engine": "indicf5"|"elevenlabs"|null, "model": str|null}}
- POST /voice/transcribe  multipart: audio (16 kHz mono 16-bit WAV, max 30 s), language
                          -> {"text": str, "engine": str}; 503 if no engine (frontend uses browser speech)
- POST /voice/speak       {text, language} -> audio/wav; 503 if unavailable (frontend uses speechSynthesis)
- STT order: local speech service (Vaani) -> Groq whisper-large-v3 -> 503. TTS: speech service -> 503.
- The speech service is a separate process in speech/ (env SPEECH_URL, default http://127.0.0.1:8100):
  GET /health -> {"stt": {"ready": bool, "model": str|null, "detail": str|null}, "tts": {same}}
  POST /stt multipart: audio, language -> {"text": str}
  POST /tts {text, language} -> audio/wav
  503 when a model is not available.

### E. WhatsApp through WATI
- Env WATI_API_ENDPOINT, WATI_API_TOKEN, WATI_WEBHOOK_SECRET. /health gains "whatsapp": {"configured": bool}.
- POST /whatsapp/webhook?secret=...  text -> a conversation turn; image or document -> download through
  WATI's media API, classify as residence_proof or photograph (ask if unsure), store with channel
  "whatsapp", reply. Dedupe by WhatsApp message id. Acknowledge quickly, process in the background.
- Match the sender to an application by the last 10 digits of its mobile field. None or several active:
  ask for the application id. Never guess.
- POST /application/{id}/send-whatsapp -> sends the PDF as a session file to that mobile. 409 without a PDF,
  503 if not configured, and pass on WATI errors (for example the 24-hour window).
- Verify request and payload formats against WATI's current docs. Never call the real WATI API.

### F. Web
- "Call mode": Start call / End call. Hands-free loop: speak the latest assistant message, record the mic
  until silence, transcribe, send to /ai/next-question with channel "voice", repeat until confirmed or
  ended. Push-to-talk and text input remain. Show stage, last transcript and which voice engine is used.
  Never record while the assistant is speaking.
- Photograph upload offers camera capture and shows a thumbnail.
- After the PDF exists: "Send to WhatsApp" button.

## Amendments v0.1 (advisor review; these override anything above)
1. Errors: request validation errors also return `{"detail": string}` (not FastAPI's list).
2. Canonical values: dates stored as YYYY-MM-DD, numbers/amounts as plain digits, phone as 10 digits.
   Compare canonical forms. The UI shows and sends these (date inputs are already ISO).
3. Merge states: a newer conflicting value replaces `proposed` (all stay in `evidence`). Matching evidence
   does not change status. While a conflict is open, new voice/text values only update `proposed`. A manual
   edit sets "user_reported" and clears `proposed`. `/confirm` on needs_confirmation or missing -> 409.
   `resolve` with "custom" and no value -> 400. PATCH with "" clears the field to "missing".
4. Document type -> fields it may fill: identity_proof: full_name, date_of_birth, address, pincode;
   address_proof: address, pincode; income_proof: annual_family_income, occupation, income_sources;
   residence_proof: years_of_residence, previous_address, address. Only ids present in the service.
   `needs_review` documents count as received, and add a warning. `missing_documents` uses
   service.documents[].id.
5. DELETE /documents/{document_id}?application_id=ID -> Application. Removes file and record and that
   document's evidence; drops `proposed` from it; a field that was only "ocr_extracted" from it returns to
   "missing". Citizen-confirmed values stay. Documents page and checklist offer delete with a confirm step.
   Re-uploading identical bytes with the same type returns the existing document.
6. Aadhaar (replaces rule 10): never store the number, not even masked. Replace with "[Aadhaar removed]"
   in values, evidence, history, conversation, filenames and stored .txt files, and before any Groq call.
   Detect 12-digit numbers (4-4-4 or unbroken, first digit 2-9) without mistaking +91 mobile numbers for
   one. Never log citizen content.
7. Consent: store {"version": "v0-draft", "language", "at"} on the application as `consent`.
8. PDF: use reportlab>=4.4 with HarfBuzz shaping (uharfbuzz), and verify श्री, प्रमाणपत्र, क्ष and ि
   visually. If ReportLab cannot do it correctly, use another renderer and say so. The next-steps part
   includes a "carry these original documents" checklist.

## Amendment: storage check

- GET /health?check=storage adds "storage_check": {"ok": true} or {"ok": false, "error": str}, and sets
  "ok" to false on failure. It makes one read that matches no record. Plain /health does not touch storage.
- A Supabase request that gets no response names the cause in its error: an invalid SUPABASE_URL, a host
  that was not found, a timeout, or a TLS failure. SUPABASE_URL is accepted quoted, without https://, or
  ending in /rest/v1.
