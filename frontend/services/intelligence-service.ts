import { apiRequest } from "@/services/api-client";
import type {
  ApiEndpointDTO,
  CodeSymbol,
  GraphResponse,
  IntelligenceJob,
  IntelligenceSummary,
  ParsingDiagnosticDTO,
} from "@/types/intelligence";

export const intelligenceService = {
  start(snapshotId: string): Promise<IntelligenceJob> {
    return apiRequest<IntelligenceJob>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/intelligence`,
      { method: "POST" }
    );
  },

  summary(snapshotId: string): Promise<IntelligenceSummary> {
    return apiRequest<IntelligenceSummary>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/intelligence`
    );
  },

  getJob(jobId: string): Promise<IntelligenceJob> {
    return apiRequest<IntelligenceJob>(
      `/api/v1/intelligence/jobs/${encodeURIComponent(jobId)}`
    );
  },

  listSymbols(
    snapshotId: string,
    params?: { search?: string; symbol_type?: string }
  ): Promise<{ items: CodeSymbol[]; total: number }> {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.symbol_type) qs.set("symbol_type", params.symbol_type);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/symbols${suffix}`
    );
  },

  listEndpoints(snapshotId: string): Promise<ApiEndpointDTO[]> {
    return apiRequest<ApiEndpointDTO[]>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/endpoints`
    );
  },

  listDiagnostics(snapshotId: string): Promise<ParsingDiagnosticDTO[]> {
    return apiRequest<ParsingDiagnosticDTO[]>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/diagnostics`
    );
  },

  getGraph(snapshotId: string, relationshipType?: string): Promise<GraphResponse> {
    const qs = relationshipType
      ? `?relationship_type=${encodeURIComponent(relationshipType)}`
      : "";
    return apiRequest<GraphResponse>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/graph${qs}`
    );
  },
};
