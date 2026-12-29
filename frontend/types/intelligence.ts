export interface IntelligenceJob {
  id: string;
  project_id: string;
  snapshot_id: string;
  status:
    | "queued"
    | "running"
    | "completed"
    | "partial"
    | "failed"
    | "cancellation_requested"
    | "cancelled";
  stage: string;
  processed_files: number;
  total_eligible_files: number;
  parser_config_version: string;
  error_code: string | null;
  error_message: string | null;
  retry_count: number;
  max_retries: number;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface IntelligenceSummary {
  snapshot_id: string;
  latest_job: IntelligenceJob | null;
  parsed_files: number;
  parsed_with_errors: number;
  unsupported_files: number;
  skipped_files: number;
  failed_files: number;
  total_symbols: number;
  classes_count: number;
  methods_count: number;
  functions_count: number;
  components_count: number;
  endpoints_count: number;
  relationships_count: number;
  unresolved_relationships_count: number;
  diagnostics_count: number;
}

export interface CodeSymbol {
  id: string;
  snapshot_id: string;
  source_file_id: string;
  relative_path: string;
  name: string;
  qualified_name: string;
  symbol_type: string;
  visibility: string | null;
  return_type: string | null;
  signature: string | null;
  start_line: number;
  end_line: number;
  start_col: number;
  end_col: number;
}

export interface ApiEndpointDTO {
  id: string;
  source_file_id: string;
  http_method: string;
  route_pattern: string;
  framework: string;
  handler_name: string | null;
  controller_name: string | null;
  middleware_refs: string[];
  related_calls: string[];
  relative_path: string;
  start_line: number;
  end_line: number;
  resolution_status: string;
  evidence: string | null;
}

export interface ParsingDiagnosticDTO {
  id: string;
  diagnostic_type: string;
  relative_path: string;
  start_line: number;
  end_line: number;
  start_col: number;
  message: string;
}

export interface GraphResponse {
  snapshot_id: string;
  nodes: Array<{ id: string; label: string; node_type: string; path?: string | null }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    relationship_type: string;
    resolution_status: string;
    relative_path: string;
    start_line: number;
    evidence?: string | null;
  }>;
  summary: {
    node_count: number;
    edge_count: number;
    cycle_count: number;
  };
  truncated: boolean;
}
