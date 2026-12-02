import type { NextConfig } from "next";

// The browser only ever talks to this web app. Every /api/* request is passed on to the
// backend inside Docker, so the session cookie stays on one origin and no CORS is needed.
const apiUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

// Docker Desktop on Windows does not pass file-change events into the container, so the web
// container sets WATCH_POLL_MS and Next.js checks the files on a timer instead (dev only).
const pollMs = Number(process.env.WATCH_POLL_MS ?? 0);

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  ...(pollMs > 0 ? { watchOptions: { pollIntervalMs: pollMs } } : {}),
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/:path*` }];
  },
};

export default nextConfig;
