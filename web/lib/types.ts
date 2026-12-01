// Mirrors docs/API.md (including "Amendments v0.1"). Keep in step with the contract.

export type Language = "en" | "hi" | "mr";
export type L10n = Record<Language, string>;

export type FieldStatus =
  | "missing"
  | "user_reported"
  | "ocr_extracted"
  | "needs_confirmation"
  | "confirmed"
  | "verified"
  | "rejected";

export type Source = "voice" | "text" | "manual" | "document";
export type FieldType = "text" | "textarea" | "date" | "number" | "phone" | "pincode";

export interface ServiceField {
  id: string;
  section: string;
  label: L10n;
  question: L10n;
  type: FieldType;
  required: boolean;
}

export interface ServiceDocument {
  id: string;
  label: L10n;
  required: boolean;
}

export interface Service {
  id: string;
  name: L10n;
  requirements_verified: false;
  sections: { id: string; label: L10n }[];
  fields: ServiceField[];
  documents: ServiceDocument[];
}

export interface Field {
  value: string | null;
  status: FieldStatus;
  source: Source | null;
  confidence: number | null;
  previous_value: string | null;
  proposed: {
    value: string;
    source: Source;
    document_id: string | null;
    confidence: number | null;
  } | null;
  evidence: { source: Source; value: string; document_id: string | null; at: string }[];
  updated_at: string | null;
  /** English spelling of a value given in Hindi or Marathi, once it is known. */
  english?: string | null;
}

export type DocumentStatus = "received" | "processed" | "needs_review" | "failed";

export interface AppDocument {
  id: string;
  document_type: string;
  filename: string;
  status: DocumentStatus;
  note: string | null;
  uploaded_at: string;
  mime_type: string;
  size_bytes: number;
  channel: "web" | "sample" | "whatsapp";
}

export type ApplicationStatus = "collecting" | "ready_for_review" | "confirmed";
/** Where the conversation is. A phone call is driven by this. */
export type Stage = "collecting" | "resolving" | "documents" | "review" | "confirmed";

export interface Validation {
  ready: boolean;
  missing_fields: string[];
  missing_documents: string[];
  conflicts: string[];
  errors: { field_id: string; message: string }[];
  warnings: { field_id: string; message: string }[];
  progress: {
    required_total: number;
    required_filled: number;
    documents_required: number;
    documents_received: number;
  };
}

export interface ConversationMessage {
  role: "assistant" | "citizen";
  text: string;
  at: string;
}

export interface Application {
  id: string;
  service_id: string;
  language: Language;
  status: ApplicationStatus;
  stage: Stage;
  fields: Record<string, Field>;
  documents: AppDocument[];
  conversation: ConversationMessage[];
  pending_field_id: string | null;
  validation: Validation;
  pdf_ready: boolean;
  created_at: string;
  updated_at: string;
  consent?: { version: string; language: Language; at: string } | null;
}

export interface ApplicationSummary {
  id: string;
  service_id: string;
  language: Language;
  status: ApplicationStatus;
  applicant_name: string | null;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface Health {
  ok: boolean;
  storage: "local" | "supabase";
  llm: { provider: "groq" | "rules"; model: string | null };
  whatsapp?: { configured: boolean };
}

export interface VoiceStatus {
  stt: { engine: string | null; model?: string | null };
  tts: { engine: string | null; model?: string | null };
}

export interface Sample {
  id: string;
  document_type: string;
  label: string;
}

export interface NextQuestionResult {
  application: Application;
  extracted: string[];
  reply: string;
  engine: "groq" | "rules";
  note: string | null;
  /** The assistant wants the call to end (confirmed, or the citizen will send documents later). */
  end_call: boolean;
}

export interface ExtractResult {
  application: Application;
  document_id: string;
  extracted: string[];
}
