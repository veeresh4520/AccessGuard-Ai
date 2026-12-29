import { API_BASE_URL, apiRequest } from "@/services/api-client";
import type { PatchDTO, PatchJobDTO } from "@/types/patch";

export const patchService = {
  generate: (findingId: string) =>
    apiRequest<PatchJobDTO>(`/api/v1/findings/${encodeURIComponent(findingId)}/patches`, { method: "POST" }),
  listForFinding: (findingId: string) =>
    apiRequest<PatchDTO[]>(`/api/v1/findings/${encodeURIComponent(findingId)}/patches`),
  getJob: (jobId: string) => apiRequest<PatchJobDTO>(`/api/v1/patch-jobs/${encodeURIComponent(jobId)}`),
  cancelJob: (jobId: string) =>
    apiRequest<PatchJobDTO>(`/api/v1/patch-jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST" }),
  review: (patchId: string, decision: "approved" | "rejected", notes = "") =>
    apiRequest<PatchDTO>(`/api/v1/patches/${encodeURIComponent(patchId)}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, notes }),
    }),
  regenerate: (patchId: string) =>
    apiRequest<PatchJobDTO>(`/api/v1/patches/${encodeURIComponent(patchId)}/regenerate`, { method: "POST" }),
  downloadUrl: (patchId: string) => `${API_BASE_URL}/api/v1/patches/${encodeURIComponent(patchId)}/download`,
};
