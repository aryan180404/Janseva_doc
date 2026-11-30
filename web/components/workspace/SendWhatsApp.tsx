"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { Session } from "@/lib/useApplication";
import { useHealth } from "../HealthProvider";

export function SendWhatsApp({ application, service, busy, run }: Session) {
  const { health } = useHealth();
  const [asking, setAsking] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const field = service.fields.find((f) => f.id === "mobile") ?? service.fields.find((f) => f.type === "phone");
  const mobile = field ? application.fields[field.id]?.value : null;
  const number = mobile ?? "the mobile number on this application";
  const blocked =
    health?.whatsapp && !health.whatsapp.configured
      ? "WhatsApp is not set up on the server."
      : field && !mobile
        ? "Add a mobile number to the form first, then confirm and create the PDF again."
        : null;

  async function send() {
    setAsking(false);
    setSent(false);
    setError(null);
    const failure = await run("whatsapp", async () => {
      await api.sendWhatsapp(application.id);
      setSent(true);
    });
    if (failure) setError(failure);
  }

  return (
    <div className="space-y-2">
      <button
        type="button"
        className="btn border-green-700 text-green-900"
        disabled={busy !== null || blocked !== null}
        aria-expanded={asking}
        onClick={() => setAsking(true)}
      >
        {busy === "whatsapp" ? "Sending…" : "Send to WhatsApp"}
      </button>
      {blocked && <p className="text-sm text-slate-600">{blocked}</p>}
      {asking && !blocked && (
        <div role="group" aria-label="Confirm sending to WhatsApp" className="alert-warn space-y-2">
          <p>Send the PDF, which contains your details, to {number} on WhatsApp?</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-primary" disabled={busy !== null} onClick={() => void send()}>
              Yes, send
            </button>
            <button type="button" className="btn" onClick={() => setAsking(false)}>
              Cancel
            </button>
          </div>
        </div>
      )}
      <p role="status" className="alert-info empty:sr-only">
        {sent ? `PDF sent to ${number} on WhatsApp.` : null}
      </p>
      {error && (
        <div role="alert" className="alert-error">
          <p className="break-words">{error}</p>
          <p>
            Send any WhatsApp message to the service from {number} first, then try again. WhatsApp only allows files
            within 24 hours of your last message.
          </p>
        </div>
      )}
    </div>
  );
}
