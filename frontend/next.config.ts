import type { NextConfig } from "next";

// Fixed when the app is built: `next build` writes the rewrite target into its output.
const API_URL = process.env.API_URL ?? "http://localhost:8080";
const dev = process.env.NODE_ENV === "development";

const csp = [
  "default-src 'self'",
  // Next.js inlines its bootstrap scripts. Nonces would force every page to render on each request.
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "media-src 'self' blob:",
  `connect-src 'self'${dev ? " ws:" : ""}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  // The browser talks to one origin, so the session cookie stays first-party.
  // "fallback" lets the upload routes in app/backend answer first.
  rewrites: async () => ({ beforeFiles: [], afterFiles: [], fallback: [{ source: "/backend/:path*", destination: `${API_URL}/:path*` }] }),
  env: { API_URL }, // read by lib/forwardUpload.ts, on the server only
  experimental: { proxyTimeout: 300_000 }, // speech and image generation can take minutes
  headers: async () => [
    {
      source: "/((?!backend/).*)",
      headers: [
        { key: "Content-Security-Policy", value: csp },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "same-origin" },
        { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=(self)" },
      ],
    },
  ],
};

export default nextConfig;
