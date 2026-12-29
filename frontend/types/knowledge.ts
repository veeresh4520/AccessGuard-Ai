export interface KnowledgeJob {
  id: string;
  project_id: string;
  snapshot_id: string;
  status: string;
  stage: string;
  eligible_files: number;
  processed_files: number;
  total_chunks: number;
  embeddings_generated: number;
  embeddings_reused: number;
  failed_chunks: number;
  embedding_model: string;
  duration_ms: number | null;
  error_code: string | null;
  error_message: string | null;
}

export interface KnowledgeStatus {
  snapshot_id: string;
  latest_job: KnowledgeJob | null;
  active_provider: string;
  active_model: string;
  embedding_dimension: number;
  total_chunks: number;
  total_embeddings: number;
  embeddings_generated: number;
  embeddings_reused: number;
  failed_chunks: number;
  duration_ms: number | null;
  ready: boolean;
}

export interface RetrievedChunk {
  chunk_id: string;
  snapshot_id: string;
  relative_path: string;
  language: string;
  symbol_id: string | null;
  qualified_symbol_name: string | null;
  chunk_type: string;
  start_line: number;
  end_line: number;
  content: string;
  token_count: number;
  score: number;
  retrieval_method: string;
  reasons: string[];
  provenance: Record<string, unknown>;
}

export interface KnowledgeSearchResponse {
  snapshot_id: string;
  query: string;
  mode: string;
  graph_expanded: boolean;
  insufficient_context: boolean;
  token_budget: number;
  tokens_used: number;
  truncated: boolean;
  items: RetrievedChunk[];
}
