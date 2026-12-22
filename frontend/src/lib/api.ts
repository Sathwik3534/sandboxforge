/**
 * Tiny typed API client.
 * - always sends cookies (httpOnly access/refresh tokens live there)
 * - echoes the CSRF cookie in X-CSRF-Token on unsafe methods (double submit)
 * - on 401, transparently rotates the refresh token once and retries
 */
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: unknown,
  ) {
    super(typeof detail === "string" ? detail : ((detail as { message?: string })?.message ?? `HTTP ${status}`));
  }
}

function csrfToken(): string | undefined {
  if (typeof document === "undefined") return undefined;
  const m = document.cookie.match(/(?:^|;\s*)sf_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : undefined;
}

let refreshing: Promise<boolean> | null = null;

export async function refreshSession(): Promise<boolean> {
  const rotate = () =>
    fetch(`${API_URL}/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: { "x-csrf-token": csrfToken() ?? "" },
    });
  // A refresh token works once, and using it twice ends the session, so tabs take turns.
  // (navigator.locks is missing on plain-http origins other than localhost.)
  refreshing ??= (async () => (navigator.locks ? await navigator.locks.request("sf-refresh", rotate) : await rotate()))()
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      setTimeout(() => (refreshing = null), 0);
    });
  return refreshing;
}

export async function api<T>(
  path: string,
  init: { method?: string; body?: unknown; signal?: AbortSignal; retry?: boolean } = {},
): Promise<T> {
  const method = init.method ?? "GET";
  const headers: Record<string, string> = {};
  if (init.body !== undefined) headers["content-type"] = "application/json";
  if (method !== "GET") headers["x-csrf-token"] = csrfToken() ?? "";
  const res = await fetch(`${API_URL}${path}`, {
    method,
    headers,
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
    credentials: "include",
    signal: init.signal,
    cache: "no-store",
  });
  if (res.status === 401 && init.retry !== false && !path.startsWith("/auth/")) {
    if (await refreshSession()) return api<T>(path, { ...init, retry: false });
  }
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function eventsUrl(kind: "submissions" | "playground", id: string): string {
  return `${API_URL}/${kind}/${id}/events`;
}
