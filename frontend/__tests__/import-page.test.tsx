import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import ImportRepositoryPage from "@/app/projects/import/page";

vi.mock("next/navigation", () => ({
  usePathname: () => "/projects/import",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/hooks/use-auth", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "dev@example.com", username: "dev_user", is_active: true, created_at: "", updated_at: "" },
    isLoading: false,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

vi.mock("@/services/system-service", () => ({
  systemService: {
    health: vi.fn().mockResolvedValue({ status: "ok", service: "accessguard-api" }),
    status: vi.fn(),
  },
}));

vi.mock("@/services/project-service", () => ({
  projectService: {
    list: vi.fn().mockResolvedValue([
      {
        id: "proj-1",
        user_id: "u1",
        name: "My Repo",
        description: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ]),
    create: vi.fn(),
    get: vi.fn(),
  },
}));

describe("ImportRepositoryPage", () => {
  it("loads projects and switches between GitHub and ZIP tabs", async () => {
    render(<ImportRepositoryPage />);

    await waitFor(() => {
      expect(screen.getByRole("option", { name: "My Repo" })).toBeInTheDocument();
    });

    expect(screen.getByRole("button", { name: /Start Repository Ingestion/i })).toBeEnabled();

    fireEvent.click(screen.getByRole("tab", { name: /ZIP Upload/i }));
    expect(screen.getByText(/Drag & drop a \.zip archive here/i)).toBeInTheDocument();
  });
});
