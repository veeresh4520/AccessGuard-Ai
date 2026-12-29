"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { FolderPlus } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { projectService } from "@/services/project-service";
import type { Project } from "@/types/api";

export function ProjectsPanel() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
      setError(
        err instanceof Error ? err.message : "Failed to load projects."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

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
    } catch (err) {
      setCreateError(
        err instanceof Error ? err.message : "Failed to create project."
      );
    } finally {
      setCreating(false);
    }
  }

  return (
    <Card id="projects">
      <CardHeader>
        <CardTitle>Projects</CardTitle>
        <CardDescription>
          Authenticated PostgreSQL persistence with user-level ownership checks
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1">
            <Label htmlFor="project-name">Project name</Label>
            <Input
              id="project-name"
              placeholder="e.g. Payments API"
              value={name}
              onChange={(e) => setName(e.target.value)}
              disabled={creating}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="project-desc">Description (optional)</Label>
            <Input
              id="project-desc"
              placeholder="Short description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              disabled={creating}
            />
          </div>
          <div className="flex items-end">
            <Button type="submit" disabled={creating} className="w-full sm:w-auto">
              <FolderPlus className="h-4 w-4" />
              <span>{creating ? "Creating..." : "Create project"}</span>
            </Button>
          </div>
        </form>

        {createError ? <Alert variant="error">{createError}</Alert> : null}
        {error ? <Alert variant="error">{error}</Alert> : null}

        {loading ? (
          <div className="h-16 animate-pulse rounded-md border border-border bg-background" />
        ) : projects.length === 0 ? (
          <div className="rounded-md border border-dashed border-border p-6 text-center text-xs text-muted">
            No projects yet. Create your first project above to verify PostgreSQL persistence.
          </div>
        ) : (
          <ul className="divide-y divide-border rounded-md border border-border bg-background">
            {projects.map((project) => (
              <li
                key={project.id}
                className="flex flex-col justify-between gap-1 p-3 sm:flex-row sm:items-center"
              >
                <div>
                  <p className="text-sm font-medium text-foreground">
                    {project.name}
                  </p>
                  <p className="text-xs text-muted">
                    {project.description ?? "No description"}
                  </p>
                </div>
                <span className="font-mono text-[11px] text-muted">
                  {project.id.slice(0, 8)}...
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
