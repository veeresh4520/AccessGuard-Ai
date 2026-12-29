import { apiRequest } from "@/services/api-client";

export interface BrowserCapabilities {
  policy_version: string;
  python_playwright_available: boolean;
  node_playwright_available: boolean;
  axe_core_available: boolean;
  chromium_available: boolean;
  trusted_fixture_enabled: boolean;
  untrusted_repository_enabled: boolean;
  untrusted_reason: string;
  visual_ai_available: boolean;
  visual_ai_reason: string;
  supported_frameworks: string[];
  allowed_actions: string[];
  blocked_targets_summary: string[];
}

export async function fetchFrontendAuditCapabilities(): Promise<BrowserCapabilities> {
  return apiRequest<BrowserCapabilities>("/api/v1/frontend-audit/capabilities");
}
