"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ApiError, api, errorMessage } from "@/lib/api";
import { formatDateTime, langOf } from "@/lib/format";
import { LAST_APPLICATION_KEY, useStored } from "@/lib/storage";
import type { ApplicationSummary, Service } from "@/lib/types";
import { useApplication, useServices } from "@/lib/useApplication";
import { ErrorNote } from "../ui";
import { ApplicationDocuments } from "./ApplicationDocuments";

export function DocumentsView() {
  const router = useRouter();
  const params = useSearchParams();
  const lastId = useStored(LAST_APPLICATION_KEY);
  const { services, error: servicesError, reload: reloadServices } = useServices();
  const [applications, setApplications] = useState<ApplicationSummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  // Where others can reach the app, the list of all applications is closed.
  const [listClosed, setListClosed] = useState(false);

  const loadList = useCallback(async () => {
    try {
      setApplications(await api.applications());
      setListError(null);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 404) {
        setListClosed(true);
        setApplications([]);
        setListError(null);
      } else setListError(errorMessage(reason));
    }
  }, []);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  // The URL wins; otherwise fall back to the last application used, if the server still has it.
  const requested = params.get("app");
  const selectedId = requested ?? (listClosed || applications?.some((a) => a.id === lastId) ? lastId : null);
  const { application, failure, busy, run, apply, reload, latest, isBusy } = useApplication(selectedId);
  const service = services?.find((s) => s.id === application?.service_id);

  const serviceName = (id: string, list: Service[] | null) => list?.find((s) => s.id === id)?.name.en ?? id;

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Documents</h1>
        <p className="text-slate-700">Add files to an application and see everything stored for it.</p>
      </div>

      <ErrorNote message={listError} onRetry={loadList} />
      <ErrorNote message={servicesError} onRetry={reloadServices} />

      <div className="card space-y-2">
        <label htmlFor="application-select" className="block font-semibold">
          Application
        </label>
        <select
          id="application-select"
          className="input"
          value={selectedId ?? ""}
          disabled={!applications || busy !== null}
          onChange={(e) =>
            router.replace(e.target.value ? `/documents?app=${encodeURIComponent(e.target.value)}` : "/documents", {
              scroll: false,
            })
          }
        >
          <option value="">{applications ? "Choose an application" : "Loading…"}</option>
          {selectedId && !applications?.some((a) => a.id === selectedId) && (
            <option value={selectedId}>{selectedId}</option>
          )}
          {applications?.map((item) => (
            <option key={item.id} value={item.id} lang={langOf(item.applicant_name ?? "", item.language)}>
              {item.applicant_name || "Name not given"} · {serviceName(item.service_id, services)} · {item.id} ·{" "}
              {item.document_count} {item.document_count === 1 ? "file" : "files"} · {formatDateTime(item.created_at)}
            </option>
          ))}
        </select>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <Link className="btn" href="/">
            Create a new application
          </Link>
          {application && (
            <Link className="link" href={`/?app=${encodeURIComponent(application.id)}`}>
              Open this application
            </Link>
          )}
        </div>
        {applications?.length === 0 && !selectedId && <p className="text-sm text-slate-600">There are no applications yet.</p>}
      </div>

      <ErrorNote message={failure?.message ?? null} onRetry={() => void reload()} />
      {selectedId && !failure && (!application || !services) && <p role="status">Loading documents…</p>}

      {application && service && (
        <ApplicationDocuments
          key={application.id}
          initialType={params.get("type")}
          application={application}
          service={service}
          busy={busy}
          run={run}
          latest={latest}
          isBusy={isBusy}
          apply={(next) => {
            apply(next);
            // Keep the file counts in the picker current.
            void loadList();
          }}
        />
      )}
    </div>
  );
}
