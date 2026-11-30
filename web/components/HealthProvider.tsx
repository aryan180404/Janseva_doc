"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, errorMessage } from "@/lib/api";
import type { Health } from "@/lib/types";

interface HealthState {
  health: Health | null;
  error: string | null;
  refresh: () => void;
}

const HealthContext = createContext<HealthState>({ health: null, error: null, refresh: () => {} });

export function HealthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<{ health: Health | null; error: string | null }>({
    health: null,
    error: null,
  });

  const refresh = useCallback(() => {
    api.health().then(
      (health) => setState({ health, error: null }),
      (error) => setState({ health: null, error: errorMessage(error) }),
    );
  }, []);

  useEffect(() => {
    refresh();
    const onVisible = () => {
      if (document.visibilityState === "visible") refresh();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [refresh]);

  return <HealthContext value={{ ...state, refresh }}>{children}</HealthContext>;
}

export function useHealth() {
  return useContext(HealthContext);
}
