"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { langOf } from "@/lib/format";
import type { Application, Service } from "@/lib/types";

/** The details filled so far, in the order of the form, with the latest change highlighted. */
export function FilledDetails({
  application,
  service,
  active,
  heading,
}: {
  application: Application;
  service: Service;
  active: boolean;
  heading?: ReactNode;
}) {
  const language = application.language;
  const known = new Set(service.sections.map((s) => s.id));
  const inFormOrder = [
    ...service.sections.flatMap((s) => service.fields.filter((f) => f.section === s.id)),
    ...service.fields.filter((f) => !known.has(f.section)),
  ];
  const filled = active
    ? inFormOrder.flatMap((definition) => {
        const field = application.fields[definition.id];
        return field && (field.value || field.proposed) ? [{ definition, field }] : [];
      })
    : [];
  // A changed value (a new address, say) counts as newest too. Ties go to the later field in the form.
  const newest = filled.reduce<(typeof filled)[number] | null>(
    (best, item) => (!best || (item.field.updated_at ?? "") >= (best.field.updated_at ?? "") ? item : best),
    null,
  );
  const newestKey = newest ? `${newest.definition.id} ${newest.field.updated_at}` : null;

  const boxRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Scroll the list only, never the page.
    const box = boxRef.current;
    const row = box?.querySelector<HTMLElement>("[data-newest]");
    if (!box || !row) return;
    const bottom = row.offsetTop + row.offsetHeight;
    if (row.offsetTop < box.scrollTop) box.scrollTop = row.offsetTop;
    else if (bottom > box.scrollTop + box.clientHeight) box.scrollTop = bottom - box.clientHeight;
  }, [newestKey]);

  // The live region stays mounted so that later additions are announced.
  return (
    <div className={active ? undefined : "sr-only"}>
      {active && (heading ?? <h3 className="text-xs font-semibold text-slate-600">Details filled</h3>)}
      {active && filled.length === 0 && <p className="text-sm">Nothing yet</p>}
      <div ref={boxRef} aria-live="polite" className="relative max-h-48 overflow-y-auto">
        <ul className="text-sm">
          {filled.map(({ definition, field }) => (
            <li
              key={definition.id}
              aria-atomic="true"
              data-newest={definition.id === newest?.definition.id ? true : undefined}
              className="rounded px-2 py-1 break-words data-newest:bg-indigo-100"
            >
              <span lang={language} className="font-semibold">
                {definition.label[language]}
              </span>
              : {field.value && <span lang={langOf(field.value, language)}>{field.value}</span>}
              {field.proposed && (
                <span className="block">
                  New value, still to be confirmed:{" "}
                  <span lang={langOf(field.proposed.value, language)}>{field.proposed.value}</span>
                </span>
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
