import type { Metadata } from "next";
import { Suspense } from "react";
import { DocumentsView } from "@/components/documents/DocumentsView";

export const metadata: Metadata = { title: "Documents · JanSeva AI" };

export default function Page() {
  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-4">
      <Suspense fallback={<p role="status">Loading…</p>}>
      <DocumentsView />
      </Suspense>
    </div>
  );
}
