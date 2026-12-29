"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import {
  ChevronDown,
  ChevronRight,
  FileCode2,
  Folder,
  FolderGit2,
  Lock,
  Upload,
} from "lucide-react";

import { AuditDashboardPanel } from "@/components/audit-dashboard-panel";
import { AuditPanel } from "@/components/audit-panel";
import { LanguageChart } from "@/components/charts/language-chart";
import { CodeViewer } from "@/components/code/code-viewer";
import { IntelligencePanel } from "@/components/intelligence-panel";
import { KnowledgePanel } from "@/components/knowledge-panel";
import { AppShell } from "@/components/layout/app-shell";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { ingestionService } from "@/services/ingestion-service";
import { projectService } from "@/services/project-service";
import type { Project } from "@/types/api";
import type {
  FileContentResponse,
  IngestionJob,
  RepositorySnapshot,
  TreeNode,
} from "@/types/ingestion";

const LANG_COLORS: Record<string, string> = {
  TypeScript: "#1D4ED8",
  JavaScript: "#A16207",
  Java: "#C2410C",
  Python: "#00684A",
  JSON: "#5C6C75",
  YAML: "#0F766E",
  SQL: "#004D36",
  HTML: "#B42318",
  CSS: "#4338CA",
  Markdown: "#475569",
  Other: "#94A3B8",
};

function TreeItem({
  node,
  onSelect,
  selectedFileId,
  depth = 0,
}: {
  node: TreeNode;
  onSelect: (node: TreeNode) => void;
  selectedFileId: string | null;
  depth?: number;
}) {
  const [open, setOpen] = useState(depth < 1);
  if (node.type === "folder") {
    return (
      <li>
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          style={{ paddingLeft: `${depth * 12 + 8}px` }}
          className="flex w-full items-center gap-1.5 rounded px-2 py-1 text-left text-xs text-foreground hover:bg-surface-hover"
        >
          {open ? <ChevronDown className="h-3.5 w-3.5 text-muted" /> : <ChevronRight className="h-3.5 w-3.5 text-muted" />}
          <Folder className="h-3.5 w-3.5 text-accent" />
          <span className="truncate font-medium">{node.name}</span>
        </button>
        {open ? (
          <ul>
            {node.children.map((child) => (
              <TreeItem
                key={child.path}
                node={child}
                onSelect={onSelect}
                selectedFileId={selectedFileId}
                depth={depth + 1}
              />
            ))}
          </ul>
        ) : null}
      </li>
    );
  }
  const active = Boolean(node.file_id && node.file_id === selectedFileId);
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(node)}
        style={{ paddingLeft: `${depth * 12 + 24}px` }}
        className={`flex w-full items-center justify-between gap-2 rounded px-2 py-1 text-left font-mono text-[11px] hover:bg-surface-hover ${
          active ? "bg-surface-hover font-semibold text-accent" : node.is_excluded ? "text-muted" : "text-foreground"
        }`}
      >
        <span className="flex min-w-0 items-center gap-1.5">
          {node.is_sensitive ? (
            <Lock className="h-3 w-3 shrink-0 text-critical" />
          ) : (
            <FileCode2 className="h-3 w-3 shrink-0 text-muted" />
          )}
          <span className="truncate">{node.name}</span>
        </span>
        {node.language && node.language !== "Other" ? (
          <span className="shrink-0 text-[10px] text-muted">{node.language}</span>
        ) : null}
      </button>
    </li>
  );
}

function ProjectDetailInner() {
  const params = useParams<{ projectId: string }>();
  const searchParams = useSearchParams();
  const projectId = params.projectId;

  const [project, setProject] = useState<Project | null>(null);
  const [snapshots, setSnapshots] = useState<RepositorySnapshot[]>([]);
  const [jobs, setJobs] = useState<IngestionJob[]>([]);
  const [selectedSnapshotId, setSelectedSnapshotId] = useState<string>("");
  const [tree, setTree] = useState<TreeNode[]>([]);
  const [fileContent, setFileContent] = useState<FileContentResponse | null>(null);
  const [highlightRange, setHighlightRange] = useState<{ start: number; end: number } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setProject(null);
    setSnapshots([]);
    setSelectedSnapshotId("");
    setTree([]);
    setError(null);
    Promise.all([
      projectService.get(projectId),
      ingestionService.listSnapshots(projectId),
      ingestionService.listProjectJobs(projectId),
    ])
      .then(([proj, snaps, jobList]) => {
        if (!mounted) return;
        setProject(proj);
        sessionStorage.setItem("accessguard-project", proj.id);
        setSnapshots(snaps);
        setJobs(jobList);
        const preferred = searchParams.get("snapshot");
        const initialSnap =
          snaps.find((s) => s.id === preferred)?.id ??
          snaps.find((s) => s.id === sessionStorage.getItem(`accessguard-snapshot-${projectId}`))?.id ?? snaps[0]?.id ?? "";
        setSelectedSnapshotId(initialSnap);
      })
      .catch((err) => {
        if (mounted) setError(err instanceof Error ? err.message : "Failed to load project.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [projectId, searchParams]);

  useEffect(() => {
    if (!selectedSnapshotId || project?.id !== projectId || !snapshots.some((s) => s.id === selectedSnapshotId)) return;
    sessionStorage.setItem(`accessguard-snapshot-${projectId}`, selectedSnapshotId);
    let mounted = true;
    setFileContent(null);
    setHighlightRange(null);
    ingestionService
      .getTree(selectedSnapshotId)
      .then((nodes) => {
        if (mounted) setTree(nodes);
      })
      .catch(() => {
        if (mounted) setTree([]);
      });
    return () => {
      mounted = false;
    };
  }, [selectedSnapshotId, projectId, project, snapshots]);

  async function handleSelectNode(node: TreeNode) {
    if (!node.file_id || !selectedSnapshotId) return;
    setHighlightRange(null);
    try {
      const content = await ingestionService.getFileContent(selectedSnapshotId, node.file_id);
      setFileContent(content);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load file preview.");
    }
  }

  async function handleSelectSymbol(fileId: string, startLine: number, endLine: number) {
    if (!selectedSnapshotId) return;
    try {
      const content = await ingestionService.getFileContent(selectedSnapshotId, fileId);
      setFileContent(content);
      setHighlightRange({ start: startLine, end: endLine });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to navigate to symbol.");
    }
  }

  const activeSnap = snapshots.find((s) => s.id === selectedSnapshotId) ?? null;
  const chartData = (activeSnap?.language_stats ?? []).map((ls) => ({
    name: ls.language,
    percent: ls.percentage,
    color: LANG_COLORS[ls.language] ?? "#94A3B8",
  }));

  return (
    <AppShell>
      <div className="space-y-6">
        {loading ? (
          <Skeleton className="h-44 w-full" />
        ) : error ? (
          <Alert variant="error">{error}</Alert>
        ) : project ? (
          <>
            <PageHeader
              title={project.name}
              description={project.description ?? "Project stored in PostgreSQL."}
              actions={
                <>
                  {snapshots.length > 0 ? (
                    <select
                      aria-label="Select repository snapshot"
                      value={selectedSnapshotId}
                      onChange={(e) => setSelectedSnapshotId(e.target.value)}
                      className="h-9 rounded-md border border-border bg-card px-2.5 font-mono text-xs text-foreground"
                    >
                      {snapshots.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.source_type.toUpperCase()} · {s.commit_sha ? s.commit_sha.slice(0, 8) : s.archive_name ?? s.id.slice(0, 8)}
                        </option>
                      ))}
                    </select>
                  ) : null}
                  <Link href={`/projects/import?project=${project.id}`}>
                    <Button size="sm">
                      <Upload className="h-3.5 w-3.5" />
                      <span>Import repository</span>
                    </Button>
                  </Link>
                </>
              }
            />

            {!activeSnap ? (
              <EmptyState
                icon={FolderGit2}
                title="No repository snapshot yet"
                description="Import a public GitHub repository or upload a ZIP archive to inspect files, languages, and frameworks."
                action={
                  <Link href={`/projects/import?project=${project.id}`}>
                    <Button size="sm">Import repository</Button>
                  </Link>
                }
              />
            ) : (
              <>
                <div className="grid gap-4 lg:grid-cols-12">
                  <Card className="lg:col-span-5">
                    <CardHeader>
                      <CardTitle className="text-sm">Snapshot Statistics</CardTitle>
                      <CardDescription className="font-mono text-[11px]">
                        {activeSnap.source_type === "github"
                          ? `${activeSnap.branch ?? "default"} @ ${activeSnap.commit_sha?.slice(0, 10) ?? "unknown"}`
                          : activeSnap.archive_name ?? "ZIP archive"}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      <div className="grid grid-cols-3 gap-2 text-center text-xs">
                        <div className="rounded border border-border bg-surface p-2">
                          <p className="text-lg font-semibold text-foreground">{activeSnap.total_files}</p>
                          <p className="text-[11px] text-muted">Total</p>
                        </div>
                        <div className="rounded border border-border bg-surface p-2">
                          <p className="text-lg font-semibold text-accent">{activeSnap.source_file_count}</p>
                          <p className="text-[11px] text-muted">Source</p>
                        </div>
                        <div className="rounded border border-border bg-surface p-2">
                          <p className="text-lg font-semibold text-muted">{activeSnap.excluded_file_count}</p>
                          <p className="text-[11px] text-muted">Excluded</p>
                        </div>
                      </div>
                      {chartData.length > 0 ? <LanguageChart data={chartData} /> : null}
                    </CardContent>
                  </Card>

                  <Card className="lg:col-span-7">
                    <CardHeader>
                      <CardTitle className="text-sm">Detected Frameworks</CardTitle>
                      <CardDescription>Manifest-based deterministic detection (no code executed)</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-2">
                      {activeSnap.framework_metadata.length === 0 ? (
                        <p className="text-xs text-muted">No supported framework manifests detected.</p>
                      ) : (
                        activeSnap.framework_metadata.map((fw) => (
                          <div
                            key={fw.name}
                            className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-surface px-3 py-2 text-xs"
                          >
                            <div>
                              <span className="font-medium text-foreground">{fw.name}</span>
                              <p className="font-mono text-[10px] text-muted">{fw.evidence}</p>
                            </div>
                            <Badge variant={fw.confidence === "confirmed" ? "success" : "warning"}>
                              {fw.confidence}
                            </Badge>
                          </div>
                        ))
                      )}
                    </CardContent>
                  </Card>
                </div>

                {/* File explorer + read-only Monaco viewer */}
                <div className="grid gap-4 lg:grid-cols-12">
                  <Card className="lg:col-span-4">
                    <CardHeader>
                      <CardTitle className="text-sm">File Explorer</CardTitle>
                    </CardHeader>
                    <CardContent className="max-h-[420px] overflow-y-auto p-2">
                      <ul>
                        {tree.map((node) => (
                          <TreeItem
                            key={node.path}
                            node={node}
                            onSelect={handleSelectNode}
                            selectedFileId={fileContent?.file_id ?? null}
                          />
                        ))}
                      </ul>
                    </CardContent>
                  </Card>

                  <div className="lg:col-span-8">
                    {!fileContent ? (
                      <EmptyState
                        icon={FileCode2}
                        title="Select a file to preview"
                        description="Source code is displayed read-only as plain text using Monaco Editor."
                      />
                    ) : fileContent.preview_status === "ok" ? (
                      <CodeViewer
                        filePath={fileContent.relative_path}
                        language={fileContent.language.toLowerCase()}
                        code={fileContent.content ?? ""}
                        highlightStart={highlightRange?.start}
                        highlightEnd={highlightRange?.end}
                        height={420}
                      />
                    ) : (
                      <Alert variant="info">
                        <strong>{fileContent.relative_path}</strong> — {fileContent.message}
                      </Alert>
                    )}
                  </div>
                </div>

                {/* Phase 3 Repository Intelligence Panel */}
                <IntelligencePanel
                  key={activeSnap.id}
                  snapshotId={activeSnap.id}
                  onSelectSymbol={handleSelectSymbol}
                />

                {/* Phase 4 Knowledge & Hybrid RAG Explorer */}
                <KnowledgePanel key={`kb-${activeSnap.id}`} snapshotId={activeSnap.id} />

                {/* Phase 5 Multi-Agent Audit Engine */}
                <AuditPanel
                  key={`audit-${activeSnap.id}`}
                  projectId={project.id}
                  snapshotId={activeSnap.id}
                />

                {/* Phase 6 Audit Dashboard & Findings Intelligence */}
                <AuditDashboardPanel
                  key={`audit-dash-${activeSnap.id}`}
                  projectId={project.id}
                  snapshotId={activeSnap.id}
                />
              </>
            )}

            {jobs.length > 0 ? (
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Ingestion History</CardTitle>
                </CardHeader>
                <CardContent className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border text-muted">
                      <tr>
                        <th className="py-2 pr-4 font-medium">Source</th>
                        <th className="py-2 pr-4 font-medium">Stage</th>
                        <th className="py-2 pr-4 font-medium">Files</th>
                        <th className="py-2 font-medium">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {jobs.map((j) => (
                        <tr key={j.id}>
                          <td className="py-2 pr-4 font-mono text-[11px]">
                            <Link href={`/projects/import?project=${project.id}&job=${j.id}`} className="text-accent hover:underline">
                              {j.source_ref}
                            </Link>
                          </td>
                          <td className="py-2 pr-4 text-muted">{j.stage}</td>
                          <td className="py-2 pr-4 font-mono">{j.processed_files}</td>
                          <td className="py-2">
                            <Badge variant={j.status === "completed" ? "success" : j.status === "failed" ? "error" : "info"}>
                              {j.status}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </CardContent>
              </Card>
            ) : null}
          </>
        ) : null}
      </div>
    </AppShell>
  );
}

export default function ProjectDetailPage() {
  return (
    <Suspense fallback={<div className="p-6 text-xs text-muted">Loading project...</div>}>
      <ProjectDetailInner />
    </Suspense>
  );
}
