import { apiRequest } from "@/services/api-client";

export interface GitHubStatusDTO {
  integration_enabled: boolean;
  review_publishing_enabled: boolean;
  fix_pr_enabled: boolean;
  app_configured: boolean;
  webhook_secret_configured: boolean;
  app_slug: string;
  required_permissions: Record<string, string>;
  missing_configuration: string[];
}

export async function fetchGitHubStatus(): Promise<GitHubStatusDTO> {
  return apiRequest<GitHubStatusDTO>("/github/status");
}
