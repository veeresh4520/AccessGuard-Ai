import { apiRequest } from "@/services/api-client";

export interface VerificationJobDTO {
  id: string;
  patch_id: string;
  execution_mode: string;
  status: string;
  stage: string;
  verdict: string;
  verdict_reason: string;
  environment_id: string | null;
  security_policy_version: string;
  baseline_build_status: string;
  patched_build_status: string;
  duration_ms: number | null;
  created_at: string;
}

export interface SandboxCapabilitiesDTO {
  security_policy_version: string;
  default_mode: string;
  modes: Record<
    string,
    { provider: string; available: boolean; supports_untrusted: boolean; reason?: string | null }
  >;
}

export const verificationService = {
  capabilities: () => apiRequest<SandboxCapabilitiesDTO>("/api/v1/sandbox/capabilities"),
  start: (patchId: string, executionMode: "untrusted_repository" | "trusted_fixture" = "untrusted_repository") =>
    apiRequest<VerificationJobDTO>(`/api/v1/patches/${encodeURIComponent(patchId)}/verifications`, {
      method: "POST",
      body: JSON.stringify({ execution_mode: executionMode, authorized: true }),
    }),
  listForPatch: (patchId: string) =>
    apiRequest<VerificationJobDTO[]>(`/api/v1/patches/${encodeURIComponent(patchId)}/verifications`),
  get: (id: string) => apiRequest<VerificationJobDTO>(`/api/v1/verifications/${encodeURIComponent(id)}`),
  cancel: (id: string) =>
    apiRequest<VerificationJobDTO>(`/api/v1/verifications/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
};
