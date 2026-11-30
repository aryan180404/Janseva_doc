"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, errorMessage } from "./api";
import type { Application, Service } from "./types";

/** Runs one change at a time. Resolves to an error message, or null on success. */
export type Run = (key: string, task: () => Promise<void>) => Promise<string | null>;

export interface Session {
  application: Application;
  service: Service;
  busy: string | null;
  run: Run;
  apply: (next: Application) => void;
  /** The newest data, even before React has re-rendered. For long-running loops. */
  latest: () => Application;
  isBusy: () => boolean;
}

export function useApplication(id: string | null) {
  const [application, setApplication] = useState<Application | null>(null);
  const [failure, setFailure] = useState<{ id: string; status: number; message: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const busyRef = useRef(false);
  // Bumped by every change, so a slower background reload cannot overwrite newer data.
  const versionRef = useRef(0);
  const latestRef = useRef<Application | null>(null);

  const commit = useCallback((next: Application) => {
    latestRef.current = next;
    setApplication(next);
  }, []);

  const load = useCallback(async () => {
    if (!id) return;
    const version = versionRef.current;
    try {
      const next = await api.application(id);
      if (versionRef.current !== version) return;
      commit(next);
      setFailure(null);
    } catch (error) {
      setFailure({ id, status: error instanceof ApiError ? error.status : 0, message: errorMessage(error) });
    }
  }, [id, commit]);

  useEffect(() => {
    // State is only set after the request resolves.
    void load();
    // Pick up changes made in another tab, such as an upload on the Documents page.
    const onVisible = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [load]);

  const apply = useCallback(
    (next: Application) => {
      if (next.id !== id) return;
      versionRef.current += 1;
      commit(next);
      setFailure(null);
    },
    [id, commit],
  );

  const run = useCallback<Run>(async (key, task) => {
    if (busyRef.current) return "Another action is still running. Try again in a moment.";
    busyRef.current = true;
    versionRef.current += 1;
    setBusy(key);
    try {
      await task();
      return null;
    } catch (error) {
      return errorMessage(error);
    } finally {
      busyRef.current = false;
      setBusy(null);
    }
  }, []);

  const latest = useCallback(() => latestRef.current as Application, []);
  const isBusy = useCallback(() => busyRef.current, []);

  return {
    latest,
    isBusy,
    application: application && application.id === id ? application : null,
    failure: failure && failure.id === id ? failure : null,
    busy,
    run,
    apply,
    reload: load,
  };
}

export function useServices() {
  const [services, setServices] = useState<Service[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setServices(await api.services());
      setError(null);
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return { services, error, reload: load };
}
