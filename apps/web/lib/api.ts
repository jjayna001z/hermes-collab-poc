// Calls the backend through /api (see next.config.ts). The browser attaches the
// hc_session cookie by itself; this code never sees or stores the token.

export type User = { username: string; display_name: string; is_admin: boolean };
export type Room = { slug: string; name: string };

export type ApiResult<T> = { status: number; data: T | null };

export async function api<T>(path: string, init?: RequestInit): Promise<ApiResult<T>> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
    cache: "no-store",
  });
  const data = res.status === 204 ? null : ((await res.json().catch(() => null)) as T | null);
  return { status: res.status, data };
}

export const login = (username: string, password: string) =>
  api<User>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });

export const logout = () => api<null>("/auth/logout", { method: "POST" });

export const me = () => api<User>("/auth/me");

export const myRooms = () => api<Room[]>("/me/tenants");

export const room = (slug: string) => api<Room>(`/tenants/${encodeURIComponent(slug)}`);
