import { describe, expect, it, vi, beforeEach } from "vitest";
import { apiRequest, ApiError } from "@/services/api-client";

describe("apiRequest", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("sends credentials: include for HttpOnly cookie auth", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ status: "ok", service: "accessguard-api" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    const data = await apiRequest<{ status: string }>("/api/v1/health");
    expect(data.status).toBe("ok");
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/health"),
      expect.objectContaining({ credentials: "include" })
    );
  });

  it("throws structured ApiError when backend returns error envelope", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: {
            code: "authentication_error",
            message: "Invalid email or password.",
            request_id: "req-123",
          },
        }),
        {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }
      )
    );

    await expect(apiRequest("/api/v1/auth/me")).rejects.toMatchObject({
      name: "ApiError",
      status: 401,
      code: "authentication_error",
      message: "Invalid email or password.",
      requestId: "req-123",
    });
  });

  it("handles network failure cleanly", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(apiRequest("/api/v1/health")).rejects.toBeInstanceOf(ApiError);
  });
});
