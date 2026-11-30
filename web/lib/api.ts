import type {
  Application,
  ApplicationSummary,
  ExtractResult,
  Health,
  Language,
  NextQuestionResult,
  Sample,
  Service,
  VoiceStatus,
} from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

/** Hosted on Vercel: the backend is under /api on this same address. */
export const SAME_ORIGIN = API_URL.startsWith("/");

const CODE_KEY = "janseva.access-code";

/** Public hosting asks for a code. A shared link can carry it after "#code=", which is never sent to any server. */
export function accessCode(): string {
  if (typeof window === "undefined") return "";
  try {
    const shared = /^#code=(.+)$/.exec(window.location.hash)?.[1];
    if (shared) {
      window.localStorage.setItem(CODE_KEY, decodeURIComponent(shared));
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
    return window.localStorage.getItem(CODE_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setAccessCode(code: string): void {
  try {
    window.localStorage.setItem(CODE_KEY, code);
  } catch {
    // Private windows: the code is asked for again next time.
  }
}

export const LOCKED_EVENT = "janseva-locked";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    const code = accessCode();
    const headers = code ? { ...(init?.headers as Record<string, string>), "X-Access-Code": code } : init?.headers;
    response = await fetch(API_URL + path, { cache: "no-store", ...init, headers });
  } catch (error) {
    // A request the caller cancelled is not a connection problem.
    if (init?.signal?.aborted) throw error;
    throw new ApiError(0, `Cannot reach the API at ${API_URL}. Check that the backend is running.`);
  }
  if (response.status === 401) window.dispatchEvent(new Event(LOCKED_EVENT));
  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    try {
      const body: unknown = await response.json();
      if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
        detail = body.detail;
      }
    } catch {
      // Not JSON: keep the generic message.
    }
    throw new ApiError(response.status, detail);
  }
  return response;
}

async function getJson<T>(path: string): Promise<T> {
  return (await send(path)).json() as Promise<T>;
}

async function postJson<T>(path: string, body?: unknown, method = "POST"): Promise<T> {
  const init: RequestInit = { method };
  if (body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(body);
  }
  return (await send(path, init)).json() as Promise<T>;
}

const enc = encodeURIComponent;

export const api = {
  health: () => getJson<Health>("/health"),
  services: () => getJson<Service[]>("/services"),
  samples: () => getJson<Sample[]>("/samples"),
  applications: () => getJson<ApplicationSummary[]>("/applications"),
  application: (id: string) => getJson<Application>(`/application/${enc(id)}`),

  createApplication: (service_id: string, language: Language) =>
    postJson<Application>("/application/create", { service_id, language, consent: true }),

  patchFields: (id: string, fields: Record<string, string>) =>
    postJson<Application>(`/application/${enc(id)}/fields`, { fields }, "PATCH"),

  nextQuestion: (application_id: string, text: string, channel: "voice" | "text") =>
    postJson<NextQuestionResult>("/ai/next-question", { application_id, text, channel }),

  resolveField: (
    id: string,
    fieldId: string,
    body: { choice: "current" | "proposed" | "custom"; value?: string; note?: string },
  ) => postJson<Application>(`/application/${enc(id)}/fields/${enc(fieldId)}/resolve`, body),

  confirmField: (id: string, fieldId: string) =>
    postJson<Application>(`/application/${enc(id)}/fields/${enc(fieldId)}/confirm`),

  addSample: (application_id: string, sample_id: string) =>
    postJson<ExtractResult>("/documents/sample", { application_id, sample_id }),

  uploadDocument: async (applicationId: string, documentType: string, file: File) => {
    const form = new FormData();
    form.append("application_id", applicationId);
    form.append("document_type", documentType);
    form.append("file", file);
    const response = await send("/documents/upload", { method: "POST", body: form });
    return response.json() as Promise<{ application: Application; document_id: string }>;
  },

  extractDocument: (application_id: string, document_id: string) =>
    postJson<ExtractResult>("/documents/extract", { application_id, document_id }),

  deleteDocument: (applicationId: string, documentId: string) =>
    postJson<Application>(
      `/documents/${enc(documentId)}?application_id=${enc(applicationId)}`,
      undefined,
      "DELETE",
    ),

  documentFile: async (applicationId: string, documentId: string) =>
    (await send(`/documents/${enc(documentId)}/file?application_id=${enc(applicationId)}`)).blob(),

  documentFileUrl: (applicationId: string, documentId: string) =>
    `${API_URL}/documents/${enc(documentId)}/file?application_id=${enc(applicationId)}`,

  voiceStatus: () => getJson<VoiceStatus>("/voice/status"),

  transcribe: async (wav: Blob, language: Language | "auto", signal?: AbortSignal) => {
    const form = new FormData();
    form.append("audio", wav, "speech.wav");
    form.append("language", language);
    const response = await send("/voice/transcribe", { method: "POST", body: form, signal });
    return response.json() as Promise<{ text: string; engine: string }>;
  },

  synthesize: async (text: string, language: Language, signal?: AbortSignal) =>
    (
      await send("/voice/speak", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, language }),
        signal,
      })
    ).blob(),

  // The contract does not define the response body, so only success or failure is used.
  sendWhatsapp: async (id: string) => {
    await send(`/application/${enc(id)}/send-whatsapp`, { method: "POST" });
  },

  english: (id: string) => postJson<Record<string, string>>(`/application/${enc(id)}/english`),
  confirmApplication: (id: string) => postJson<Application>(`/application/${enc(id)}/confirm`),
  generatePdf: (id: string) => postJson<Application>(`/application/${enc(id)}/generate-pdf`),
  pdfUrl: (id: string) => `${API_URL}/application/${enc(id)}/pdf`,
  pdfBlob: async (id: string) => (await send(`/application/${enc(id)}/pdf`)).blob(),

  submit: (id: string) =>
    postJson<{ status: "manual_submission_required"; message: string }>(`/application/${enc(id)}/submit`),
};
