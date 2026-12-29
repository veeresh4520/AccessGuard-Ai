import { apiRequest } from "@/services/api-client";

export interface ScenarioDefinition {
  scenario_type: string;
  title: string;
  description: string;
  supported_modes: string[];
  required_dependencies: string[];
  preconditions: string[];
  allowed_parameters: string[];
  safety_restrictions: string[];
  execution_strategy: string;
  expected_observations: string[];
  cleanup_strategy: string;
}

export interface SimulationCapabilities {
  policy_version: string;
  trusted_fixture_enabled: boolean;
  untrusted_repository_enabled: boolean;
  untrusted_reason: string;
  toxiproxy_available: boolean;
  wiremock_available: boolean;
  docker_available: boolean;
  supported_scenarios: ScenarioDefinition[];
  blocked_targets_summary: string[];
}

export async function fetchSimulationCapabilities(): Promise<SimulationCapabilities> {
  return apiRequest<SimulationCapabilities>("/api/v1/simulation/capabilities");
}
