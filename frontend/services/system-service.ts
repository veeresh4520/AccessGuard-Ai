import { apiRequest } from "@/services/api-client";
import type { HealthResponse, SystemStatusResponse } from "@/types/api";

export const systemService = {
  health(): Promise<HealthResponse> {
    return apiRequest<HealthResponse>("/api/v1/health");
  },
  status(): Promise<SystemStatusResponse> {
    return apiRequest<SystemStatusResponse>("/api/v1/system/status");
  },
};
