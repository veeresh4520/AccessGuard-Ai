import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";

import { DemoTaskPanel } from "@/components/demo-task-panel";
import { taskService } from "@/services/task-service";

vi.mock("@/services/task-service", () => ({
  taskService: {
    submitDemo: vi.fn(),
    getStatus: vi.fn(),
  },
}));

describe("DemoTaskPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows queued then completed after polling real backend status", async () => {
    vi.mocked(taskService.submitDemo).mockResolvedValueOnce({
      task_id: "task-abc-123",
      status: "queued",
    });
    vi.mocked(taskService.getStatus).mockResolvedValueOnce({
      task_id: "task-abc-123",
      status: "completed",
      result: { character_count: 10 },
    });

    render(<DemoTaskPanel />);
    fireEvent.click(screen.getByRole("button", { name: /run demo task/i }));

    await waitFor(() => {
      expect(screen.getByText("Queued")).toBeInTheDocument();
    });

    await waitFor(
      () => {
        expect(screen.getByText("Completed")).toBeInTheDocument();
      },
      { timeout: 2500 }
    );
  });

  it("shows failed state when task fails", async () => {
    vi.mocked(taskService.submitDemo).mockResolvedValueOnce({
      task_id: "task-fail-1",
      status: "queued",
    });
    vi.mocked(taskService.getStatus).mockResolvedValueOnce({
      task_id: "task-fail-1",
      status: "failed",
      error: "Background task failed during execution.",
    });

    render(<DemoTaskPanel />);
    fireEvent.click(screen.getByRole("checkbox", { name: /simulate worker failure/i }));
    fireEvent.click(screen.getByRole("button", { name: /run demo task/i }));

    await waitFor(
      () => {
        expect(screen.getByText("Failed")).toBeInTheDocument();
        expect(
          screen.getByText("Background task failed during execution.")
        ).toBeInTheDocument();
      },
      { timeout: 2500 }
    );
  });
});
