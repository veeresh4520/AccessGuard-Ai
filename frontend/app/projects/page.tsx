"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  FolderGit2,
  FolderPlus,
  LayoutGrid,
  List,
  Search,
  Upload,
} from "lucide-react";

import { AppShell } from "@/components/layout/app-shell";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { projectService } from "@/services/project-service";
import type { Project } from "@/types/api";

export default function ProjectsPage() {
  const { toast } = useToast();
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [view, setView] = useState<"grid" | "list">("grid");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<"newest" | "name">("newest");

  const [modalOpen, setModalOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await projectService.list();
      setProjects(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load projects.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = q
      ? projects.filter(
          (p) =>
            p.name.toLowerCase().includes(q) ||
            (p.description ?? "").toLowerCase().includes(q)
        )
      : [...projects];
    if (sortBy === "name") {
      list.sort((a, b) => a.name.localeCompare(b.name));
    } else {
      list.sort((a, b) => b.created_at.localeCompare(a.created_at));
    }
    return list;
  }, [projects, search, sortBy]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setCreateError(null);
    if (name.trim().length < 2) {
      setCreateError("Project name must be at least 2 characters.");
      return;
    }
    setCreating(true);
    try {
      const created = await projectService.create({
        name: name.trim(),
        description: description.trim() || undefined,
      });
      setProjects((prev) => [created, ...prev]);
      setName("");
      setDescription("");
      setModalOpen(false);
      toast(`Project "${created.name}" created in PostgreSQL.`, "success");
    } catch (err) {
      setCreateError(
        err instanceof Error ? err.message : "Failed to create project."
      );
    } finally {
      setCreating(false);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Projects"
          description="Live project management backed by PostgreSQL with per-user ownership isolation."
          actions={
            <>
              <Link href="/projects/import">
                <Button variant="outline" size="sm">
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Import repo</span>
                </Button>
              </Link>
              <Button size="sm" onClick={() => setModalOpen(true)}>
                <FolderPlus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>New project</span>
              </Button>
            </>
          }
        />

        {/* Toolbar */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 sm:max-w-sm">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted" />
            <Input
              aria-label="Search projects"
              placeholder="Search projects..."
              className="pl-8"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className="flex items-center gap-2">
            <select
              aria-label="Sort projects"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as "newest" | "name")}
              className="h-9 rounded-md border border-border bg-surface px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <option value="newest">Sort: Newest</option>
              <option value="name">Sort: Name</option>
            </select>
            <div className="flex rounded-md border border-border bg-surface p-0.5">
              <button
                type="button"
                aria-label="Grid view"
                onClick={() => setView("grid")}
                className={`rounded p-1.5 ${view === "grid" ? "bg-background text-accent" : "text-muted"}`}
              >
                <LayoutGrid className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                aria-label="List view"
                onClick={() => setView("list")}
                className={`rounded p-1.5 ${view === "list" ? "bg-background text-accent" : "text-muted"}`}
              >
                <List className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>

        {error ? <Alert variant="error">{error}</Alert> : null}

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-32 w-full" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={FolderGit2}
            title={projects.length === 0 ? "No projects yet" : "No matching projects"}
            description={
              projects.length === 0
                ? "Create your first project and import a repository."
                : "Try adjusting your search query."
            }
            action={
              <div className="flex flex-wrap justify-center gap-2">
                <Button size="sm" onClick={() => setModalOpen(true)}>
                  Create project
                </Button>
              </div>
            }
          />
        ) : view === "grid" ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filtered.map((project) => (
              <Link key={project.id} href={`/projects/${project.id}`}>
                <Card className="h-full transition-colors hover:border-accent/50">
                  <CardContent className="flex h-full flex-col justify-between gap-3 p-4">
                    <div className="space-y-1.5">
                      <div className="flex items-start justify-between gap-2">
                        <h2 className="truncate text-sm font-semibold text-foreground">
                          {project.name}
                        </h2>
                        <Badge variant="neutral">No scan yet</Badge>
                      </div>
                      <p className="line-clamp-2 text-xs text-muted">
                        {project.description ?? "No description provided."}
                      </p>
                    </div>
                    <div className="flex items-center justify-between border-t border-border pt-2.5 text-[11px] text-muted">
                      <span className="font-mono">{project.id.slice(0, 8)}</span>
                      <span>Open project</span>
                    </div>
                  </CardContent>
                </Card>
              </Link>
            ))}
          </div>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-border bg-surface">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-muted">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Name</th>
                  <th className="px-4 py-2.5 font-medium">Description</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {filtered.map((p) => (
                  <tr key={p.id} className="hover:bg-background/60">
                    <td className="px-4 py-3 font-medium">
                      <Link href={`/projects/${p.id}`} className="text-foreground hover:text-accent">
                        {p.name}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-muted">
                      {p.description ?? "—"}
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant="neutral">No source imported</Badge>
                    </td>
                    <td className="px-4 py-3 font-mono text-muted">
                      {new Date(p.created_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <Dialog
          open={modalOpen}
          onClose={() => setModalOpen(false)}
          title="Create Project"
          description="Saves a new project owned by your account in PostgreSQL"
        >
          <form onSubmit={handleCreate} className="space-y-4">
            {createError ? <Alert variant="error">{createError}</Alert> : null}
            <div className="space-y-1.5">
              <Label htmlFor="modal-project-name">Project name</Label>
              <Input
                id="modal-project-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Orders Microservice"
                disabled={creating}
                required
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="modal-project-desc">Description (optional)</Label>
              <Input
                id="modal-project-desc"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Short summary"
                disabled={creating}
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={creating}>
                {creating ? "Creating..." : "Create project"}
              </Button>
            </div>
          </form>
        </Dialog>
      </div>
    </AppShell>
  );
}
