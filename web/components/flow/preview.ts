// Development only: a made-up application, so every scene can be looked at without making a call.
import type { Application, Field, Service } from "@/lib/types";

const VALUES: Record<string, string> = {
  full_name: "Asha Patil",
  guardian_name: "Ramesh Patil",
  date_of_birth: "1995-03-03",
  mobile: "9876543210",
  address: "12 Lake Road, Shivaji Nagar, Pune",
  district: "Pune",
  pincode: "411005",
  occupation: "Tailor",
  annual_family_income: "250000",
  years_of_residence: "12",
  family_members_count: "3",
  family_member_names: "Ramesh Patil, Meena Patil",
};

const HINDI: Record<string, string> = {
  full_name: "आशा पाटिल",
  address: "12 लेक रोड, शिवाजी नगर, पुणे",
  family_member_names: "रमेश पाटिल, मीना पाटिल",
};

export function previewApplication(service: Service, kind: string, language: "en" | "hi" = "en"): Application {
  const complete = kind !== "dashboard";
  const mismatch = kind === "mismatch";
  const required = service.fields.filter((f) => f.required);
  const filledCount = complete ? service.fields.length : 4;
  const fields: Record<string, Field> = {};
  service.fields.forEach((spec, index) => {
    const english = index < filledCount ? (VALUES[spec.id] ?? null) : null;
    const value = language === "hi" && english ? (HINDI[spec.id] ?? english) : english;
    const clash = mismatch && spec.id === "address";
    fields[spec.id] = {
      value,
      status: clash ? "needs_confirmation" : value ? "user_reported" : "missing",
      source: value ? "voice" : null,
      confidence: value ? 0.8 : null,
      previous_value: null,
      proposed: clash
        ? { value: "45 Station Road, Wardha", source: "document", document_id: null, confidence: 0.9 }
        : null,
      evidence: [],
      updated_at: null,
      english: value !== english ? english : null,
    };
  });
  const missing = required.filter((f) => !fields[f.id].value).map((f) => f.id);
  const withDocuments = mismatch || kind === "ready" || kind === "submitted" || kind === "visit";
  const now = "2026-11-30T12:00:00+00:00";
  const question = mismatch
    ? "Current address has two different values. First: 12 Lake Road, Shivaji Nagar, Pune. Second: 45 Station Road, Wardha. Which is correct?"
    : complete
      ? withDocuments
        ? "Please check your details. Is everything correct?"
        : "Got it. I still need your proof of residence. Please add it now, or say later."
      : "Got it. You are living at which address right now?";
  return {
    id: "JS-preview0000000000",
    service_id: service.id,
    language,
    status: "collecting",
    stage: mismatch ? "resolving" : complete ? (withDocuments ? "review" : "documents") : "collecting",
    fields,
    documents: withDocuments
      ? service.documents.map((d) => ({
          id: d.id,
          document_type: d.id,
          filename: d.id === "photograph" ? "photo.jpg" : "residence.pdf",
          status: "processed",
          note: null,
          uploaded_at: now,
          mime_type: "application/pdf",
          size_bytes: 1000,
          channel: "web",
        }))
      : [],
    conversation: [{ role: "assistant", text: question, at: now }],
    pending_field_id: mismatch ? "address" : (missing[0] ?? null),
    validation: {
      ready: withDocuments && !mismatch,
      missing_fields: missing,
      missing_documents: withDocuments ? [] : service.documents.map((d) => d.id),
      conflicts: mismatch ? ["address"] : [],
      errors: [],
      warnings: [],
      progress: {
        required_total: required.length,
        required_filled: required.length - missing.length,
        documents_required: service.documents.length,
        documents_received: withDocuments ? service.documents.length : 0,
      },
    },
    pdf_ready: false,
    created_at: now,
    updated_at: now,
  };
}
