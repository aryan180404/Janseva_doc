"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LAST_APPLICATION_KEY, useStored } from "@/lib/storage";
import { useHealth } from "./HealthProvider";

export function SiteHeader() {
  const pathname = usePathname();
  const lastId = useStored(LAST_APPLICATION_KEY);
  const { error, refresh } = useHealth();
  const query = lastId ? `?app=${encodeURIComponent(lastId)}` : "";
  const links = [
    { path: "/", label: "Home" },
    { path: "/documents", label: "Documents" },
  ];

  // "/" is the call screen (and the workspace reached by URL): no navigation there.
  if (pathname === "/") return null;

  return (
    <header className="border-b border-slate-200 bg-white">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-white focus:px-3 focus:py-2 focus:shadow"
      >
        Skip to content
      </a>
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2">
        <p className="text-lg font-bold">JanSeva AI</p>
        <nav aria-label="Main" className="flex gap-1">
          {links.map((link) => (
            <Link
              key={link.path}
              href={link.path === "/" ? "/" : `${link.path}${query}`}
              aria-current={pathname === link.path ? "page" : undefined}
              className="rounded-lg px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 aria-[current=page]:bg-indigo-100 aria-[current=page]:text-indigo-900"
            >
              {link.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex flex-wrap items-center gap-2 text-xs text-slate-700" role="status">
          {error && (
            <>
              <span className="badge border-red-300 bg-red-50 text-red-900" title={error}>
                API unreachable
              </span>
              <button type="button" className="link" onClick={refresh}>
                Retry
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
