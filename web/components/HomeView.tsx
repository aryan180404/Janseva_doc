"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { JanSevaFlow } from "./flow/JanSevaFlow";
import { Workspace } from "./workspace/Workspace";

export function HomeView() {
  const id = useSearchParams().get("app");
  if (!id) {
    return <JanSevaFlow />;
  }
  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-4">
      <Link href="/" className="btn mb-4">
        Home
      </Link>
      <Workspace key={id} id={id} />
    </div>
  );
}