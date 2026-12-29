import { apiRequest } from "@/services/api-client";
import type { KnowledgeJob, KnowledgeSearchResponse, KnowledgeStatus } from "@/types/knowledge";

export const knowledgeService = {
  startIndex(snapshotId: string): Promise<KnowledgeJob> {
    return apiRequest<KnowledgeJob>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/knowledge/index`,
      { method: "POST" }
    );
  },

  status(snapshotId: string): Promise<KnowledgeStatus> {
    return apiRequest<KnowledgeStatus>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/knowledge/status`
    );
  },

  search(
    snapshotId: string,
    payload: {
      query: string;
      mode: "semantic" | "keyword" | "hybrid";
      top_k: number;
      use_graph: boolean;
    }
  ): Promise<KnowledgeSearchResponse> {
    return apiRequest<KnowledgeSearchResponse>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/knowledge/search`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },
};
