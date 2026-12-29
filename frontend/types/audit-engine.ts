export interface LLMStatusDTO {
  provider: string;
  model: string | null;
  configured: boolean;
  reachable: boolean;
  is_cloud: boolean;
  paid_usage_allowed: boolean;
  cloud_transfer_allowed: boolean;
  error: string | null;
}

export interface AuditDTO {
  id: string;
  project_id: string;
  snapshot_id: string;
  status: string;
  stage: string;
  llm_provider: string;
  llm_model: string | null;
  coverage_json: Record<string, unknown>;
  total_candidate_findings: number;
  total_findings: number;
  rejected_findings: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  total_requests: number;
  duration_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface AgentRunDTO {
  id: string;
  agent_name: string;
  prompt_version: string;
  llm_provider: string;
  llm_model: string | null;
  status: string;
  findings_count: number;
  prompt_tokens: number;
  completion_tokens: number;
  token_measurement: string;
  duration_ms: number | null;
  error_message: string | null;
}

export interface FindingDTO {
  id: string;
  category: string;
  title: string;
  severity: string;
  evidence_status: string;
  confidence: string;
  runtime_verification_status: string;
  triage_status: string;
  triage_version: number;
  relative_path: string;
  start_line: number;
  end_line: number;
  original_excerpt: string;
  root_cause: string;
  failure_explanation: string;
  suggested_fix: string;
  suggested_code?: string;
  agent_name: string;
  prompt_version: string;
  llm_model: string | null;
  limitations: string;
}

export interface AuditSummaryDTO {
  audit_id: string;
  project_id: string;
  project_name: string;
  snapshot_id: string;
  snapshot_commit_sha: string | null;
  status: string;
  stage: string;
  llm_provider: string;
  llm_model: string | null;
  duration_ms: number | null;
  created_at: string;
  total_candidate_findings: number;
  total_findings: number;
  rejected_findings: number;
  by_severity: Record<string, number>;
  by_category: Record<string, number>;
  by_agent: Record<string, number>;
  by_evidence_status: Record<string, number>;
  by_triage_status: Record<string, number>;
  agent_status_counts: Record<string, number>;
  token_usage: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    total_requests: number;
  };
  disclaimer: string;
}

export interface PaginatedFindingsDTO {
  items: FindingDTO[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface FindingSourceSliceDTO {
  status: string;
  snapshot_id: string;
  relative_path: string;
  language: string;
  start_line: number;
  end_line: number;
  slice_start_line: number;
  highlight_start: number;
  highlight_end: number;
  content: string | null;
  message: string | null;
}

export interface TriageEventDTO {
  id: string;
  previous_status: string;
  new_status: string;
  reason: string;
  notes: string;
  created_at: string;
}

export interface AuditComparisonDTO {
  base_audit_id: string;
  target_audit_id: string;
  counts: {
    newly_detected: number;
    recurring: number;
    not_detected: number;
  };
  newly_detected: Array<{ id: string; title: string; severity: string; relative_path: string; start_line: number }>;
  recurring: Array<{ id: string; title: string; severity: string; relative_path: string; start_line: number }>;
  not_detected: Array<{ id: string; title: string; severity: string; relative_path: string; start_line: number }>;
  uncertainties: string[];
}
