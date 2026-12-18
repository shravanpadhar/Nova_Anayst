import { getByok } from "./byok";

export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public hint = "",
    public requestId = "",
    public status = 0,
  ) {
    super(message);
  }
}

export const API = "/api/py";

export function apiHeaders(extra: HeadersInit = {}): Headers {
  const h = new Headers(extra);
  const key = getByok();
  if (key) h.set("X-User-Gemini-Key", key);
  return h;
}

export async function toApiError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json();
    const e = body?.error ?? {};
    return new ApiError(e.code ?? "INTERNAL", e.message ?? res.statusText, e.hint ?? "", e.request_id ?? "", res.status);
  } catch {
    return new ApiError(res.status === 404 ? "NOT_FOUND" : "INTERNAL", `Request failed (${res.status}).`, "", "", res.status);
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = apiHeaders(init.headers);
  if (init.body && typeof init.body === "string" && !headers.has("content-type")) headers.set("content-type", "application/json");
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, { ...init, headers, credentials: "same-origin" });
  } catch {
    throw new ApiError("NETWORK", "Can't reach the Nova API.", "Check your connection; locally, make sure `npm run dev:all` is running.");
  }
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as T;
}

export const get = <T>(path: string) => api<T>(path);
export const post = <T>(path: string, body?: unknown) => api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
export const put = <T>(path: string, body: unknown) => api<T>(path, { method: "PUT", body: JSON.stringify(body) });
export const del = <T>(path: string) => api<T>(path, { method: "DELETE" });
