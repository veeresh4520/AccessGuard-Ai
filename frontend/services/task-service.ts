import { apiRequest } from "@/services/api-client";
import type {
  DemoTaskInput,
  DemoTaskSubmitResponse,
  TaskStatusResponse,
} from "@/types/api";

export const taskService = {
  submitDemo(input: DemoTaskInput): Promise<DemoTaskSubmitResponse> {
    return apiRequest<DemoTaskSubmitResponse>("/api/v1/tasks/demo", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },
  getStatus(taskId: string): Promise<TaskStatusResponse> {
    return apiRequest<TaskStatusResponse>(
      `/api/v1/tasks/${encodeURIComponent(taskId)}`
    );
  },
};
