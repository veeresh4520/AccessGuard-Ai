"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { Alert } from "@/components/ui/alert";
import { ingestionService } from "@/services/ingestion-service";
import { projectService } from "@/services/project-service";
import type { Project } from "@/types/api";
import type { RepositorySnapshot } from "@/types/ingestion";

export function ProjectWorkspace({ children }: { children: (projectId: string, snapshotId: string) => ReactNode }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [snapshots, setSnapshots] = useState<RepositorySnapshot[]>([]);
  const [snapshotId, setSnapshotId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    projectService.list().then((list) => {
      if (!active) return;
      setProjects(list);
      const saved = sessionStorage.getItem("accessguard-project");
      setProjectId(list.find((p) => p.id === saved)?.id ?? list[0]?.id ?? "");
    }).catch((e) => { if (active) setError(e instanceof Error ? e.message : "Unable to load projects."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setSnapshots([]);
    setSnapshotId("");
    if (!projectId) return () => { active = false; };
    setLoading(true);
    setError(null);
    ingestionService.listSnapshots(projectId).then((list) => {
      if (!active) return;
      setSnapshots(list);
      const saved = sessionStorage.getItem(`accessguard-snapshot-${projectId}`);
      setSnapshotId(list.find((s) => s.id === saved)?.id ?? list[0]?.id ?? "");
    }).catch((e) => { if (active) setError(e instanceof Error ? e.message : "Unable to load snapshots."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [projectId]);

  return <div className="space-y-4">
    {error && <Alert variant="error">{error}</Alert>}
    <div className="flex flex-wrap gap-3 rounded border border-border bg-card p-4">
      <label className="text-sm">Project <select aria-label="Select project" value={projectId} onChange={(e) => { setSnapshotId(""); setSnapshots([]); sessionStorage.setItem("accessguard-project", e.target.value); setProjectId(e.target.value); }} className="ml-2 rounded border border-border bg-background p-2">{projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
      <label className="text-sm">Snapshot <select aria-label="Select snapshot" value={snapshotId} onChange={(e) => { sessionStorage.setItem(`accessguard-snapshot-${projectId}`, e.target.value); setSnapshotId(e.target.value); }} className="ml-2 rounded border border-border bg-background p-2" disabled={!snapshots.length}>{snapshots.map((s) => <option key={s.id} value={s.id}>{s.archive_name ?? s.repo_name ?? s.id.slice(0, 8)} · {new Date(s.created_at).toLocaleString()}</option>)}</select></label>
    </div>
    {loading ? <p>Loading project data…</p> : !projectId ? <p>No projects yet. <Link className="text-accent underline" href="/projects">Create a project</Link>.</p> : !snapshotId ? <p>No snapshot for this project. <Link className="text-accent underline" href={`/projects/import?project=${encodeURIComponent(projectId)}`}>Import a repository</Link>.</p> : children(projectId, snapshotId)}
  </div>;
}
