export interface ApiErrorDetail {
  field: string;
  message: string;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    request_id?: string;
    details?: ApiErrorDetail[];
  };
}

export interface HealthResponse {
  status: "ok";
  service: string;
}

export interface ReadinessResponse {
  status: "ready" | "not_ready";
  checks: Record<string, boolean>;
}

export interface ComponentStatus {
  status: "up" | "down" | "degraded";
  latency_ms?: number | null;
  detail?: string | null;
}

export interface SystemStatusResponse {
  status: "healthy" | "degraded";
  timestamp: string;
  components: {
    api: ComponentStatus;
    database: ComponentStatus;
    redis: ComponentStatus;
    celery_worker: ComponentStatus;
  };
}

export interface User {
  id: string;
  email: string;
  username: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface LoginResponse {
  user: User;
  token_type: string;
  expires_in: number;
}

export interface RegisterInput {
  email: string;
  username: string;
  password: string;
}

export interface LoginInput {
  email: string;
  password: string;
}

export interface Project {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateProjectInput {
  name: string;
  description?: string;
}

export type TaskState = "queued" | "running" | "completed" | "failed";

export interface DemoTaskInput {
  message: string;
  simulate_failure?: boolean;
}

export interface DemoTaskSubmitResponse {
  task_id: string;
  status: "queued";
}

export interface TaskStatusResponse {
  task_id: string;
  status: TaskState;
  result?: Record<string, unknown> | null;
  error?: string | null;
}
