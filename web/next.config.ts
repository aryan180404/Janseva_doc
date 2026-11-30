import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // A self-contained server for the Docker image.
  output: "standalone",
  // The API also allows http://127.0.0.1:3000, so let the dev server serve it too.
  allowedDevOrigins: ["127.0.0.1"],
  // Stops `next dev` from writing AGENTS.md / CLAUDE.md files into the project.
  agentRules: false,
  // The badge would cover the call buttons on a phone.
  devIndicators: false,
  turbopack: { root: __dirname },
};

export default nextConfig;
