import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProjectWorkspace } from "@/components/project-workspace";

vi.mock("@/services/project-service", () => ({ projectService: { list: vi.fn().mockResolvedValue([{ id: "p1", name: "Alpha" }, { id: "p2", name: "Beta" }]) } }));
vi.mock("@/services/ingestion-service", () => ({ ingestionService: { listSnapshots: vi.fn((id: string) => Promise.resolve(id === "p1" ? [{ id: "s1", archive_name: "one.zip", created_at: "2026-01-01" }, { id: "s2", archive_name: "two.zip", created_at: "2026-01-01" }] : [{ id: "s3", archive_name: "three.zip", created_at: "2026-01-01" }])) } }));

describe("project-scoped workspace", () => {
  beforeEach(() => sessionStorage.clear());
  it("switches snapshots and clears the old snapshot when the project changes", async () => {
    render(<ProjectWorkspace>{(projectId, snapshotId) => <p>{projectId}:{snapshotId}</p>}</ProjectWorkspace>);
    expect(await screen.findByText("p1:s1")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Select snapshot"), { target: { value: "s2" } });
    expect(screen.getByText("p1:s2")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Select project"), { target: { value: "p2" } });
    expect(screen.queryByText("p2:s2")).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("p2:s3")).toBeInTheDocument());
  });
  it("restores a valid project and snapshot when navigating back", async () => {
    sessionStorage.setItem("accessguard-project", "p1");
    sessionStorage.setItem("accessguard-snapshot-p1", "s2");
    render(<ProjectWorkspace>{(projectId, snapshotId) => <p>{projectId}:{snapshotId}</p>}</ProjectWorkspace>);
    expect(await screen.findByText("p1:s2")).toBeInTheDocument();
  });
});
