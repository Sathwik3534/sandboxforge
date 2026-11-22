import { NextResponse, type NextRequest } from "next/server";

/**
 * Strict, nonce-based Content-Security-Policy on every page.
 * - scripts: only ours (nonce + strict-dynamic). Monaco's loader is the one
 *   pinned external origin (cdn.jsdelivr.net), see docs/DECISIONS.md D10.
 * - connect-src: only the API origin (fetch + SSE).
 * - no inline event handlers, no plugins, no framing, no base-uri tricks.
 */
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const MONACO_CDN = "https://cdn.jsdelivr.net";

export function middleware(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const dev = process.env.NODE_ENV !== "production";
  const apiOrigin = API.startsWith("http") ? new URL(API).origin : "";
  // Only upgrade subresources when we are actually served over HTTPS (behind Caddy);
  // doing it on plain-http localhost would break API calls.
  const https = request.nextUrl.protocol === "https:" || request.headers.get("x-forwarded-proto") === "https";
  const csp = [
    `default-src 'self'`,
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic' ${MONACO_CDN}${dev ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' 'unsafe-inline' ${MONACO_CDN}`, // Framer Motion & Monaco set inline styles
    `img-src 'self' data: blob:`,
    `font-src 'self' data: ${MONACO_CDN}`,
    `connect-src 'self' ${apiOrigin} ${MONACO_CDN}${dev ? " ws:" : ""}`,
    `worker-src 'self' blob:`,
    `frame-src 'none'`,
    `frame-ancestors 'none'`,
    `object-src 'none'`,
    `base-uri 'none'`,
    `form-action 'self'`,
    https ? "upgrade-insecure-requests" : "",
  ]
    .filter(Boolean)
    .join("; ");

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  const res = NextResponse.next({ request: { headers: requestHeaders } });
  res.headers.set("Content-Security-Policy", csp);
  return res;
}

export const config = {
  matcher: [{ source: "/((?!_next/static|_next/image|favicon.ico|icon.svg).*)" }],
};
