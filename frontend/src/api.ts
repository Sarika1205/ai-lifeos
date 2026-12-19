export const API = (import.meta.env.VITE_API_URL as string) || "http://localhost:8000";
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
  if (!r.ok) {
    const msg = (d && (typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail ?? d))) || r.statusText;
    throw new Error(r.status === 403 ? `Not permitted: ${msg}` : msg);
  }
  return d as T;
}
export type User = { id: number; email: string; name: string; role: string };
export type Elder = { id: number; name: string; birth_year: number; my_role: string };
