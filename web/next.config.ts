import type { NextConfig } from "next";

// Docker: the backend, reached only through this website (see docker-compose.yml).
const backend = process.env.API_INTERNAL_URL;

const nextConfig: NextConfig = {
  // A self-contained server for the Docker image; Vercel builds its own.
  output: process.env.VERCEL ? undefined : "standalone",
  // On Vercel the backend is on the same address, under /api (see vercel.json).
  env: process.env.VERCEL
    ? { NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || "/api", NEXT_PUBLIC_SMALL_UPLOADS: "1" }
    : undefined,
  rewrites: backend ? async () => [{ source: "/api/:path*", destination: `${backend}/:path*` }] : undefined,
  // Reading a document can take longer than the usual 30 seconds.
  experimental: backend ? { proxyTimeout: 120_000 } : undefined,
  // The API also allows http://127.0.0.1:3000, so let the dev server serve it too.
  allowedDevOrigins: ["127.0.0.1"],
  // Stops `next dev` from writing AGENTS.md / CLAUDE.md files into the project.
  agentRules: false,
  // The badge would cover the call buttons on a phone.
  devIndicators: false,
  turbopack: { root: __dirname },
};

export default nextConfig;
