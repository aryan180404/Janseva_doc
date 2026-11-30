import type { RefObject } from "react";
import { ISO_DATE, langOf } from "@/lib/format";
import type { FieldType, Language } from "@/lib/types";

/** The input control for a schema field type. */
export function ValueInput({
  id,
  type,
  value,
  storedValue,
  language,
  onChange,
  inputRef,
  describedBy,
  invalid,
  autoFocus,
}: {
  id: string;
  type: FieldType;
  value: string;
  /** What the server holds, used to avoid hiding a date that is not in ISO form. */
  storedValue: string;
  language: Language;
  onChange: (value: string) => void;
  inputRef?: RefObject<HTMLInputElement | null>;
  describedBy?: string;
  invalid?: boolean;
  autoFocus?: boolean;
}) {
  const shared = {
    id,
    value,
    className: "input",
    autoComplete: "off",
    autoFocus,
    "aria-describedby": describedBy,
    "aria-invalid": invalid || undefined,
    lang: value ? langOf(value, language) : language,
  };

  if (type === "textarea") {
    return <textarea {...shared} rows={3} onChange={(e) => onChange(e.target.value)} />;
  }

  const isDate = type === "date" && (!storedValue || ISO_DATE.test(storedValue));
  return (
    <input
      {...shared}
      ref={inputRef}
      type={isDate ? "date" : type === "phone" ? "tel" : "text"}
      inputMode={type === "number" || type === "pincode" || type === "phone" ? "numeric" : undefined}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}
