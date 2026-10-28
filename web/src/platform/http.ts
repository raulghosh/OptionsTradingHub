/** A failed API call. `status` is 0 when the server could not be reached at all. */
export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(url: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new ApiError(0, "The server could not be reached.");
  }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const detail =
      body && typeof body === "object" && "detail" in body && typeof body.detail === "string"
        ? body.detail
        : `${response.status} ${response.statusText}`;
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export function getJson<T>(url: string): Promise<T> {
  return request<T>(url, { headers: { Accept: "application/json" } });
}

/** Writes carry X-Calscan-Client: a custom header forces a CORS preflight the API never grants,
 * so another site open in the same browser can't make them. */
export function postJson<T>(url: string): Promise<T> {
  return request<T>(url, {
    method: "POST",
    headers: { Accept: "application/json", "X-Calscan-Client": "web" },
  });
}
