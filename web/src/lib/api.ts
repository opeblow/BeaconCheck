export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export function token(): string | null {
  return typeof window === "undefined" ? null : window.localStorage.getItem("traverse_session");
}

export function authHeaders(): HeadersInit {
  const value = token();
  return value ? { Authorization: `Bearer ${value}` } : {};
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers: { ...authHeaders(), ...(init.headers ?? {}) },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = body.detail;
    const message = typeof detail === "string"
      ? detail
      : Array.isArray(detail)
        ? detail.map((item: { msg?: string; loc?: unknown[] }) => item.msg ?? item.loc?.join(" ")).filter(Boolean).join("; ")
        : "";
    throw new Error(message || `Request failed (${response.status}).`);
  }
  if (response.status === 204) return undefined as T;
  const type = response.headers.get("content-type") ?? "";
  return (type.includes("application/json") ? response.json() : response.text()) as Promise<T>;
}

export function screenState(): string {
  if (typeof window === "undefined") return "";
  return new URLSearchParams(window.location.search).get("state") ?? "";
}
