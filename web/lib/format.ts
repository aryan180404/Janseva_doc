import type {
  Application,
  ApplicationStatus,
  DocumentStatus,
  FieldStatus,
  FieldType,
  Language,
  Service,
  Source,
  Stage,
} from "./types";

export const LANGUAGES: { id: Language; native: string; english: string }[] = [
  { id: "en", native: "English", english: "English" },
  { id: "hi", native: "हिन्दी", english: "Hindi" },
  { id: "mr", native: "मराठी", english: "Marathi" },
];

export const BCP47: Record<Language, string> = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" };

export function languageName(language: Language): string {
  return LANGUAGES.find((l) => l.id === language)?.english ?? language;
}

/** `lang` attribute for free text that may or may not be in Devanagari. */
export function langOf(text: string, appLanguage: Language): Language {
  if (!/[ऀ-ॿ]/.test(text)) return "en";
  return appLanguage === "mr" ? "mr" : "hi";
}

export const FIELD_STATUS: Record<FieldStatus, { label: string; className: string }> = {
  missing: { label: "Missing", className: "border-slate-300 bg-slate-100 text-slate-700" },
  user_reported: { label: "You reported", className: "border-sky-300 bg-sky-50 text-sky-900" },
  ocr_extracted: { label: "Read from document", className: "border-violet-300 bg-violet-50 text-violet-900" },
  needs_confirmation: { label: "Needs confirmation", className: "border-amber-400 bg-amber-100 text-amber-950" },
  confirmed: { label: "Confirmed", className: "border-green-400 bg-green-50 text-green-900" },
  verified: { label: "Verified", className: "border-green-600 bg-green-100 text-green-950" },
  rejected: { label: "Rejected", className: "border-red-300 bg-red-50 text-red-900" },
};

export const DOCUMENT_STATUS: Record<DocumentStatus, { label: string; className: string }> = {
  received: { label: "Received", className: "border-sky-300 bg-sky-50 text-sky-900" },
  processed: { label: "Processed", className: "border-green-400 bg-green-50 text-green-900" },
  needs_review: { label: "Needs review", className: "border-amber-400 bg-amber-100 text-amber-950" },
  failed: { label: "Failed", className: "border-red-300 bg-red-50 text-red-900" },
};

export const APPLICATION_STATUS: Record<ApplicationStatus, { label: string; className: string }> = {
  collecting: { label: "Collecting details", className: "border-sky-300 bg-sky-50 text-sky-900" },
  ready_for_review: { label: "Ready for review", className: "border-amber-400 bg-amber-100 text-amber-950" },
  confirmed: { label: "Confirmed", className: "border-green-400 bg-green-50 text-green-900" },
};

export const STAGE_LABEL: Record<Stage, string> = {
  collecting: "Collecting details",
  resolving: "Resolving a conflict",
  documents: "Waiting for documents",
  review: "Review",
  confirmed: "Confirmed",
};

export const SOURCE_LABEL: Record<Source, string> = {
  voice: "voice",
  text: "typed message",
  manual: "form edit",
  document: "document",
};

export const CHANNEL_LABEL = { web: "Web upload", sample: "Sample", whatsapp: "WhatsApp" } as const;

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatConfidence(confidence: number | null): string | null {
  if (confidence === null) return null;
  return `${Math.round((confidence <= 1 ? confidence * 100 : confidence))}% confidence`;
}

export function fieldLabel(service: Service | undefined, fieldId: string, language: Language): string {
  return service?.fields.find((f) => f.id === fieldId)?.label[language] ?? fieldId;
}

export function documentLabel(service: Service | undefined, documentType: string, language: Language): string {
  return service?.documents.find((d) => d.id === documentType)?.label[language] ?? documentType;
}

export function describeExtraction(application: Application, service: Service | undefined, extracted: string[]): string {
  const read = extracted.length
    ? `Read ${extracted.length === 1 ? "1 detail" : `${extracted.length} details`}: ${extracted
        .map((id) => fieldLabel(service, id, "en"))
        .join(", ")}.`
    : "No details were read from this file.";
  const conflicts = application.validation.conflicts.length;
  if (!conflicts) return read;
  return `${read} ${conflicts === 1 ? "1 conflict needs" : `${conflicts} conflicts need`} your decision.`;
}

export const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/**
 * Turns typed input into the contract's canonical form (YYYY-MM-DD, plain digits, 10-digit phone).
 * "" is valid and clears the field. Range and length rules stay with the backend.
 */
export function canonicalValue(type: FieldType, raw: string): { value: string } | { error: string } {
  const text = raw.trim();
  if (!text || type === "text" || type === "textarea") return { value: text };
  if (type === "date") {
    return ISO_DATE.test(text) ? { value: text } : { error: "Enter the date as YYYY-MM-DD." };
  }
  const ascii = text.replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x0966));
  if (type === "phone") {
    let phone = ascii.replace(/[\s()-]/g, "");
    if (phone.startsWith("+91")) phone = phone.slice(3);
    else if (phone.length === 12 && phone.startsWith("91")) phone = phone.slice(2);
    else if (phone.length === 11 && phone.startsWith("0")) phone = phone.slice(1);
    return /^\d{10}$/.test(phone) ? { value: phone } : { error: "Enter a 10-digit phone number." };
  }
  // Amounts may be typed with ₹ and commas. Anything else is rejected rather than silently dropped.
  const digits = ascii.replace(type === "number" ? /[\s,₹]/g : /\s/g, "");
  return /^\d+$/.test(digits) ? { value: digits } : { error: "Enter digits only, for example 240000." };
}
