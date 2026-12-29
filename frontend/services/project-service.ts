import { apiRequest } from "@/services/api-client";
import type { CreateProjectInput, Project } from "@/types/api";

export const projectService = {
  list(): Promise<Project[]> {
    return apiRequest<Project[]>("/api/v1/projects");
  },
  create(input: CreateProjectInput): Promise<Project> {
    return apiRequest<Project>("/api/v1/projects", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },
  get(id: string): Promise<Project> {
    return apiRequest<Project>(`/api/v1/projects/${encodeURIComponent(id)}`);
  },
};
