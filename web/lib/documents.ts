// Upload rules from the contract. The server repeats them and inspects the content.

import { api, SMALL_UPLOADS } from "./api";
import { describeExtraction } from "./format";
import type { Application, Sample, Service } from "./types";

const MAX_BYTES = 10 * 1024 * 1024;
const HOSTED_BYTES = 4 * 1024 * 1024;
const LONGEST_SIDE = 2400;

async function fitForHost(file: File): Promise<File> {
  if (!SMALL_UPLOADS || file.size <= HOSTED_BYTES || !file.type.startsWith("image/")) return file;
  const tooLarge = new Error(`${file.name}: The photo is too large to send. Please use one under 4 MB.`);
  let image: ImageBitmap;
  try {
    image = await createImageBitmap(file);
  } catch {
    throw tooLarge;
  }
  const scale = Math.min(1, LONGEST_SIDE / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  const context = canvas.getContext("2d");
  if (context) {
    context.fillStyle = "#fff"; // see-through PNGs would turn black
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
  }
  image.close();
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.85));
  if (!context || !blob || blob.size > HOSTED_BYTES) throw tooLarge;
  return new File([blob], file.name.replace(/\.[^.]+$/, "") + ".jpg", { type: "image/jpeg" });
}

export function allowedExtensions(documentType: string): string[] {
  return documentType === "photograph" ? [".jpg", ".jpeg", ".png"] : [".pdf", ".jpg", ".jpeg", ".png", ".txt"];
}

export function uploadRejection(file: File, documentType: string): string | null {
  const allowed = allowedExtensions(documentType);
  const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  if (!allowed.includes(extension)) return `Not accepted for this document. Use ${allowed.join(", ")}.`;
  if (file.size === 0) return "The file is empty.";
  if (file.size > MAX_BYTES) return "The file is larger than 10 MB.";
  // Vercel refuses requests over 4.5 MB. Photos are made smaller before sending; other files cannot be.
  if (SMALL_UPLOADS && file.size > HOSTED_BYTES && !file.type.startsWith("image/")) {
    return "The file is larger than 4 MB. Please use a smaller file or a photo of the document.";
  }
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
  const result = await api.uploadDocument(application.id, documentType, await fitForHost(file));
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
