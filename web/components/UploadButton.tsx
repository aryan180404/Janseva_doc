"use client";

import { useRef } from "react";
import { allowedExtensions } from "@/lib/documents";
import type { ServiceDocument } from "@/lib/types";

export function UploadButton({
  requirement,
  disabled,
  onFile,
}: {
  requirement: ServiceDocument;
  disabled: boolean;
  onFile: (file: File) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const label = requirement.id === "photograph" ? "Upload photo" : "Upload and read";
  return (
    <>
      <button
        type="button"
        className="btn"
        disabled={disabled}
        aria-label={`${label}: ${requirement.label.en}`}
        onClick={() => inputRef.current?.click()}
      >
        {label}
      </button>
      <input
        ref={inputRef}
        type="file"
        hidden
        accept={allowedExtensions(requirement.id).join(",")}
        data-document-type={requirement.id}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) onFile(file);
        }}
      />
    </>
  );
}
