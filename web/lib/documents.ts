// Upload rules from the contract. The server repeats them and inspects the content.

import { api } from "./api";
import { describeExtraction } from "./format";
import type { Application, Sample, Service } from "./types";

const MAX_BYTES = 10 * 1024 * 1024;

export function allowedExtensions(documentType: string): string[] {
  return documentType === "photograph" ? [".jpg", ".jpeg", ".png"] : [".pdf", ".jpg", ".jpeg", ".png", ".txt"];
}

export function uploadRejection(file: File, documentType: string): string | null {
  const allowed = allowedExtensions(documentType);
  const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  if (!allowed.includes(extension)) return `Not accepted for this document. Use ${allowed.join(", ")}.`;
  if (file.size === 0) return "The file is empty.";
  if (file.size > MAX_BYTES) return "The file is larger than 10 MB.";
  return null;
}

/** Uploads a file and reads it straight away, except a photograph. Resolves to a note for the citizen. */
export async function storeDocument(
  application: Application,
  service: Service,
  documentType: string,
  file: File,
  apply: (next: Application) => void,
): Promise<string> {
  const reason = uploadRejection(file, documentType);
  if (reason) throw new Error(`${file.name}: ${reason}`);
  const before = new Set(application.documents.map((d) => d.id));
  const result = await api.uploadDocument(application.id, documentType, file);
  apply(result.application);
  const stored = result.application.documents.find((d) => d.id === result.document_id);
  const note = before.has(result.document_id) ? "That file was already added." : `Uploaded ${file.name}.`;
  if (documentType === "photograph" || stored?.status !== "received") return note;
  const read = await api.extractDocument(application.id, result.document_id);
  apply(read.application);
  return `${note} ${describeExtraction(read.application, service, read.extracted)}`;
}

export async function addSampleDocument(
  application: Application,
  service: Service,
  sample: Sample,
  apply: (next: Application) => void,
): Promise<string> {
  const before = new Set(application.documents.map((d) => d.id));
  const result = await api.addSample(application.id, sample.id);
  apply(result.application);
  const note = before.has(result.document_id) ? "That sample was already added. " : "Sample added. ";
  if (sample.document_type === "photograph") return note;
  return note + describeExtraction(result.application, service, result.extracted);
}

export async function downloadPdf(applicationId: string): Promise<void> {
  const blob = await api.pdfBlob(applicationId);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `janseva-${applicationId}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
