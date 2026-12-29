import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";

import { SystemStatusPanel } from "@/components/system-status-panel";
import { systemService } from "@/services/system-service";

vi.mock("@/services/system-service", () => ({
  systemService: {
    health: vi.fn(),
    status: vi.fn(),
  },
}));

describe("SystemStatusPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders component statuses returned by backend", async () => {
    vi.mocked(systemService.status).mockResolvedValueOnce({
      status: "healthy",
      timestamp: new Date().toISOString(),
      components: {
        api: { status: "up", latency_ms: 0, detail: "FastAPI running" },
        database: { status: "up", latency_ms: 2.5, detail: "PostgreSQL reachable" },
        redis: { status: "up", latency_ms: 0.7, detail: "Redis reachable" },
        celery_worker: { status: "up", detail: "1 worker(s) responding" },
      },
    });

    render(<SystemStatusPanel />);

    await waitFor(() => {
      expect(screen.getByText("PostgreSQL reachable")).toBeInTheDocument();
      expect(screen.getByText("Redis reachable")).toBeInTheDocument();
      expect(screen.getByText("1 worker(s) responding")).toBeInTheDocument();
    });
  });

  it("renders error alert when backend is unreachable", async () => {
    vi.mocked(systemService.status).mockRejectedValueOnce(
      new Error("Unable to reach the backend API.")
    );

    render(<SystemStatusPanel />);

    await waitFor(() => {
      expect(
        screen.getByText("Unable to reach the backend API.")
      ).toBeInTheDocument();
    });
  });
});
