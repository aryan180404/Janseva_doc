import type { L10n, Language } from "@/lib/types";

export function Badge({ label, className }: { label: string; className: string }) {
  return <span className={`badge ${className}`}>{label}</span>;
}

/** Schema text in the application language, with an English gloss underneath for other languages. */
export function Bilingual({ text, language }: { text: L10n; language: Language }) {
  return (
    <>
      <span lang={language}>{text[language] || text.en}</span>
      {language !== "en" && <span className="block text-xs font-normal text-slate-600">{text.en}</span>}
    </>
  );
}

export function ErrorNote({ message, onRetry }: { message: string | null; onRetry?: () => void }) {
  if (!message) return null;
  return (
    <div role="alert" className="alert-error flex flex-wrap items-center justify-between gap-2">
      <span className="break-words">{message}</span>
      {onRetry && (
        <button type="button" className="btn" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}
