export type IngestionStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancellation_requested"
  | "cancelled";

export interface IngestionJob {
  id: string;
  project_id: string;
  user_id: string;
  source_type: "github" | "zip";
  source_ref: string;
  requested_branch: string | null;
  upload_filename: string | null;
  status: IngestionStatus;
  stage: string;
  processed_files: number;
  total_files: number | null;
  error_code: string | null;
  error_message: string | null;
  retry_count: number;
  max_retries: number;
  snapshot_id: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface LanguageStat {
  language: string;
  file_count: number;
  bytes: number;
  percentage: number;
}

export interface FrameworkEvidence {
  name: string;
  confidence: "confirmed" | "heuristic";
  manifest_path: string;
  evidence: string;
}

export interface RepositorySnapshot {
  id: string;
  project_id: string;
  ingestion_job_id: string | null;
  source_type: "github" | "zip";
  repository_url: string | null;
  owner: string | null;
  repo_name: string | null;
  branch: string | null;
  commit_sha: string | null;
  archive_name: string | null;
  archive_sha256: string | null;
  manifest_hash: string;
  total_files: number;
  source_file_count: number;
  excluded_file_count: number;
  total_bytes: number;
  language_stats: LanguageStat[];
  framework_metadata: FrameworkEvidence[];
  status: string;
  created_at: string;
}

export interface TreeNode {
  name: string;
  path: string;
  type: "folder" | "file";
  file_id?: string | null;
  language?: string | null;
  size_bytes?: number | null;
  is_excluded: boolean;
  is_sensitive: boolean;
  children: TreeNode[];
}

export interface FileContentResponse {
  file_id: string;
  relative_path: string;
  language: string;
  size_bytes: number;
  encoding: string | null;
  line_count: number | null;
  preview_status: "ok" | "binary" | "oversized" | "sensitive" | "unavailable";
  message?: string | null;
  content?: string | null;
}
