import type { ApiErrorDetail, ApiErrorEnvelope } from "@/types/api";

export const API_BASE_URL =
  (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly requestId?: string;
  public readonly details?: ApiErrorDetail[];

  constructor(
    message: string,
    status: number,
    code = "api_error",
    requestId?: string,
    details?: ApiErrorDetail[]
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(url, {
      ...options,
      headers,
      // Send and receive HttpOnly auth cookies automatically (never localStorage).
      credentials: "include",
    });
  } catch {
    throw new ApiError(
      "Unable to reach the backend API. Ensure the FastAPI server is running.",
      0,
      "network_error"
    );
  }

  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");
  let payload: unknown = null;
  if (isJson) {
    try {
      payload = await response.json();
    } catch {
      throw new ApiError(
        "Received an invalid JSON response from the backend API.",
        response.status,
        "invalid_json_response"
      );
    }
  }

  if (!response.ok) {
    const err = payload as Partial<ApiErrorEnvelope> | null;
    const message =
      err?.error?.message ?? `Request failed with status ${response.status}.`;
    throw new ApiError(
      message,
      response.status,
      err?.error?.code ?? "http_error",
      err?.error?.request_id ?? response.headers.get("X-Request-ID") ?? undefined,
      err?.error?.details
    );
  }

  return payload as T;
}
