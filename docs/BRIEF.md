# JanSeva AI: design summary

Condensed from the owner's "Complete System Design and Architecture" brief.

## Product
Conversational assistant that helps citizens in India prepare government certificate applications in their
preferred language. Citizens speak, send documents on WhatsApp, resolve conflicts, review a live form, and
receive a bilingual PDF (preferred language + English) with next steps. It prepares applications. It does
not issue certificates or submit them unless an authorized integration or assisted operator exists.

Core principle: every channel (voice, WhatsApp, OCR, manual edit) updates ONE application record.

## Stack
| Layer | Choice |
|---|---|
| Frontend | Next.js, React, Tailwind CSS (Vercel) |
| Backend | Python, FastAPI (Render) plus a background worker |
| Database | Supabase PostgreSQL (source of truth) |
| Files | Supabase Storage, private bucket |
| Realtime | Supabase Realtime |
| Messaging | WhatsApp Business Platform Cloud API (brief). Note: the owner has since logged into WATI, a WhatsApp provider with its own API |
| STT | Vaani or compatible |
| TTS | IndicF5 |
| LLM | an LLM API (provider not chosen) |
| OCR | engine/service (not chosen) |
| PDF | Python ReportLab |

## Services (first phase)
Income certificate, domicile certificate, ration card, birth certificate, PAN assistance. Caste certificates
later. Driving licence and passport not initial. Forms are schema-driven.

## Rules
- LLM never decides eligibility or invents requirements, offices, appointments or police verification.
- Deterministic backend code does required-field checks, validation and document comparison.
- Field sources: citizen-reported, document-extracted, authoritative verification.
- Field statuses: missing, user reported, OCR extracted, needs confirmation, verified, rejected.
- On conflict never auto-pick a value; ask the citizen, record the clarification.
- Keep field history (previous value, source, confidence, timestamp).
- Next steps are one of: confirmed appointment / verification pending / no visit required.
- A prepared application is never shown as submitted.
- Editing data invalidates earlier review.

## Tables
users, applications, application_fields, service_schemas, documents, conversations, field_history,
application_requirements, application_events.

## WhatsApp documents
Webhook -> media id -> backend downloads -> private storage -> metadata row -> OCR job. If a sender has
several active applications, ask which one. Dedupe by WhatsApp message id. Acknowledge webhooks quickly.

## API (brief)
POST /application/create, GET /application/{id}, PATCH /application/{id}/fields, POST /voice/transcribe,
POST /ai/next-question, GET+POST /whatsapp/webhook, POST /documents/extract, POST /application/validate,
POST /application/{id}/generate-pdf, POST /application/{id}/submit.

## Security
Private storage, authenticated access, server-side secrets, signed URLs, file type/size checks, webhook
authenticity checks, audit log, consent, retention/deletion policy, do not send whole identity documents to
LLMs, synthetic documents for testing, applicable Indian data-protection and Aadhaar rules before production.

## Owner decisions (2026-11-30, override the brief above)
- This is a college-style project. Eventual channel: a phone call service. For the project: microphone + web app.
- No state-specific rules.
- Services: income certificate, domicile certificate, ration card.
- Documents for the prototype: one proof of residency and one photograph. Nothing else.
- WhatsApp through WATI.
- A good Groq LLM processes everything (conversation and documents).
- Speech uses the open-source models named in the brief: Vaani for speech-to-text, IndicF5 for text-to-speech.
- Everything else: defaults are fine (Aadhaar numbers never stored, citizen uses it alone).

## Current phase
Owner: "for now let's build a simple front end to test functionality and focus on making the product better."
So: a local prototype with stand-ins for external services. Contract in docs/API.md.
