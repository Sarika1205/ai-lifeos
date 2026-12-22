// Base URL of the FastAPI backend. Empty string = same origin: in production the frontend's
// host proxies /api/* to the backend (see vercel.json), so no CORS configuration is needed.
export const API: string =
  (import.meta.env.VITE_API_URL as string | undefined) ?? (import.meta.env.DEV ? "http://localhost:8000" : "");
export const getToken = () => localStorage.getItem("token");
export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const r = await fetch(API + path, {
    method,
    headers: { "Content-Type": "application/json", ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const t = await r.text();
  let d: any = null;
  try { d = t ? JSON.parse(t) : null; } catch { d = t; }
  if (r.status === 401 && getToken() && !path.startsWith("/api/auth/")) {
    // Token expired or revoked: drop the stale session and return to the sign-in screen.
    localStorage.clear();
    window.location.reload();
  }
  if (!r.ok) {
    const msg = (d && (typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail ?? d))) || r.statusText;
    throw new Error(r.status === 403 ? `Not permitted: ${msg}` : msg);
  }
  return d as T;
}
export type User = { id: number; email: string; name: string; role: string };
export type Elder = { id: number; name: string; birth_year: number; my_role: string };
