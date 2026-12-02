export type Profile = { id: string; name: string; email: string; active_organization_id: string | null };
export type Role = "owner" | "admin" | "member";
export type Organization = { id: string; name: string; role: Role };
export type Member = { id: string; name: string; role: Role };
export type Session = { id: string; created_at: string; expires_at: string; current: boolean };
export const profileKey = ["identity", "profile"] as const;

export class ApiError extends Error {
  constructor(readonly status: number) { super("Identity request failed"); }
}

export async function identityResponse(path: string, method = "GET", body?: object, key?: string, signal?: AbortSignal): Promise<Response> {
  const base = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
  const response = await fetch(`${base}/api/v1${path}`, {
    method,
    credentials: "include",
    headers: method === "GET" ? undefined : { "Content-Type": "application/json", "X-Finora-CSRF": "1", ...(key ? { "Idempotency-Key": key } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
    signal,
  });
  if (!response.ok) throw new ApiError(response.status);
  return response;
}

export async function identityApi<T>(path: string, method = "GET", body?: object, key?: string, signal?: AbortSignal): Promise<T> {
  const response = await identityResponse(path, method, body, key, signal);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
