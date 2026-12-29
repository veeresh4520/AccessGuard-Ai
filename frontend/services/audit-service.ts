import { API_BASE_URL, apiRequest } from "@/services/api-client";
import type {
  AgentRunDTO,
  AuditComparisonDTO,
  AuditDTO,
  AuditSummaryDTO,
  FindingDTO,
  FindingSourceSliceDTO,
  LLMStatusDTO,
  PaginatedFindingsDTO,
  TriageEventDTO,
} from "@/types/audit-engine";

export const auditService = {
  getLlmStatus: () => apiRequest<LLMStatusDTO>("/api/v1/llm/status"),
  startAudit: (
    snapshotId: string,
    body: { use_llm?: boolean; run_scanners?: boolean; max_tasks?: number } = {}
  ) =>
    apiRequest<AuditDTO>(`/api/v1/snapshots/${encodeURIComponent(snapshotId)}/audits`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listProjectAudits: (projectId: string) =>
    apiRequest<AuditDTO[]>(`/api/v1/projects/${encodeURIComponent(projectId)}/audits`),
  getAudit: (auditId: string) => apiRequest<AuditDTO>(`/api/v1/audits/${encodeURIComponent(auditId)}`),
  getSummary: (auditId: string) =>
    apiRequest<AuditSummaryDTO>(`/api/v1/audits/${encodeURIComponent(auditId)}/summary`),
  getAgents: (auditId: string) =>
    apiRequest<AgentRunDTO[]>(`/api/v1/audits/${encodeURIComponent(auditId)}/agents`),
  getFindings: (auditId: string) =>
    apiRequest<FindingDTO[]>(`/api/v1/audits/${encodeURIComponent(auditId)}/findings`),
  searchFindings: (
    auditId: string,
    params: {
      q?: string;
      severity?: string;
      category?: string;
      evidence_status?: string;
      triage_status?: string;
      sort_by?: string;
      sort_dir?: string;
      limit?: number;
      offset?: number;
    } = {}
  ) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<PaginatedFindingsDTO>(
      `/api/v1/audits/${encodeURIComponent(auditId)}/findings/search${suffix}`
    );
  },
  getFindingSource: (findingId: string, contextLines = 25) =>
    apiRequest<FindingSourceSliceDTO>(
      `/api/v1/findings/${encodeURIComponent(findingId)}/source?context_lines=${contextLines}`
    ),
  updateTriage: (
    findingId: string,
    payload: { status: string; reason?: string; notes?: string; expected_version?: number }
  ) =>
    apiRequest<FindingDTO>(`/api/v1/findings/${encodeURIComponent(findingId)}/triage`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getTriageHistory: (findingId: string) =>
    apiRequest<TriageEventDTO[]>(`/api/v1/findings/${encodeURIComponent(findingId)}/triage-history`),
  compareAudits: (baseAuditId: string, targetAuditId: string) =>
    apiRequest<AuditComparisonDTO>(
      `/api/v1/audits/${encodeURIComponent(baseAuditId)}/compare/${encodeURIComponent(targetAuditId)}`
    ),
  getReportUrl: (auditId: string, format: "json" | "html") =>
    `${API_BASE_URL}/api/v1/audits/${encodeURIComponent(auditId)}/reports/${format}`,
  cancelAudit: (auditId: string) =>
    apiRequest<AuditDTO>(`/api/v1/audits/${encodeURIComponent(auditId)}/cancel`, { method: "POST" }),
  retryAudit: (auditId: string) =>
    apiRequest<AuditDTO>(`/api/v1/audits/${encodeURIComponent(auditId)}/retry`, { method: "POST" }),
};
