export interface PatchJobDTO {
  id: string;
  finding_id: string;
  status: string;
  stage: string;
  revision_attempts: number;
  max_revisions: number;
  llm_provider: string;
  llm_model: string | null;
  total_tokens: number;
  duration_ms: number | null;
  error_message: string | null;
}

export interface PatchDTO {
  id: string;
  patch_job_id: string;
  finding_id: string;
  snapshot_id: string;
  version_number: number;
  parent_patch_id: string | null;
  validation_status: string;
  review_status: string;
  runtime_verification_status: string;
  root_cause: string;
  repair_strategy: string;
  unified_diff: string;
  files_changed_count: number;
  lines_added: number;
  lines_removed: number;
  static_validation_json: { valid?: boolean; errors?: string[]; git_apply_status?: string; git_apply_message?: string };
  critic_review_json: { decision?: string; rationale?: string; observations?: string[]; uncertainty?: string };
  suggested_tests: string[];
  llm_provider: string;
  llm_model: string | null;
  reviewer_notes: string;
  created_at: string;
}
