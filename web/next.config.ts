import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // A self-contained server for the Docker image; Vercel builds its own.
  output: process.env.VERCEL ? undefined : "standalone",
  // On Vercel the backend is on the same address, under /api (see vercel.json).
  env: process.env.VERCEL ? { NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || "/api" } : undefined,
  // The API also allows http://127.0.0.1:3000, so let the dev server serve it too.
  allowedDevOrigins: ["127.0.0.1"],
  // Stops `next dev` from writing AGENTS.md / CLAUDE.md files into the project.
  agentRules: false,
  // The badge would cover the call buttons on a phone.
  devIndicators: false,
  turbopack: { root: __dirname },
};

export default nextConfig;
