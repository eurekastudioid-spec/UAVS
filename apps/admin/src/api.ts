export const API_BASE_URL =
  (import.meta.env.VITE_ADMIN_API_BASE_URL ?? "").trim() || "/api/v1";

export class AdminApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "AdminApiError";
    this.status = status;
  }
}

function errorDetail(body: unknown): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") {
      return detail;
    }
  }
  return "";
}

export async function adminFetch<T>(
  path: string,
  token: string | null,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (init.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
  } catch {
    throw new AdminApiError("Tidak dapat terhubung ke backend.", 0);
  }
  if (!response.ok) {
    let detail = "";
    try {
      detail = errorDetail(await response.json());
    } catch {
      // Body is not JSON.
    }
    throw new AdminApiError(detail || `Server membalas HTTP ${response.status}.`, response.status);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
