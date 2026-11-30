import { Suspense } from "react";
import { HomeView } from "@/components/HomeView";

export default function Page() {
  return (
    <Suspense fallback={<p role="status">Loading…</p>}>
      <HomeView />
    </Suspense>
  );
}
