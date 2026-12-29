"use client";

import {
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle2,
  FileArchive,
  GitBranch,
  Loader2,
  RotateCcw,
  Trash2,
  Upload,
  XCircle,
} from "lucide-react";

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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PageHeader } from "@/components/ui/page-header";
import { ingestionService } from "@/services/ingestion-service";
import { projectService } from "@/services/project-service";
import type { Project } from "@/types/api";
import type { IngestionJob } from "@/types/ingestion";

const STAGE_LABELS: Record<string, string> = {
  validating_input: "Validating input",
  downloading_repository: "Downloading repository from GitHub",
  extracting_archive: "Safely extracting ZIP archive",
  inspecting_files: "Inspecting repository files",
  filtering_files: "Filtering excluded directories",
  calculating_hashes: "Calculating SHA-256 hashes & metadata",
  detecting_languages: "Detecting programming languages",
  detecting_frameworks: "Detecting frameworks",
  finalizing_snapshot: "Finalizing immutable snapshot",
  completed: "Completed",
};

function ImportContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialProjectId = searchParams.get("project") ?? "";
  const initialJobId = searchParams.get("job") ?? "";

  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState(initialProjectId);
  const [loadingProjects, setLoadingProjects] = useState(true);

  const [tab, setTab] = useState<"github" | "zip">("github");
  const [repoUrl, setRepoUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);

  const [uploadPercent, setUploadPercent] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [job, setJob] = useState<IngestionJob | null>(null);

  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
    };
  }, []);

  useEffect(() => {
    projectService
      .list()
      .then((list) => {
        if (!mountedRef.current) return;
        setProjects(list);
        if (!initialProjectId && list.length > 0) {
          setProjectId(list[0].id);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (mountedRef.current) setLoadingProjects(false);
      });
  }, [initialProjectId]);

  const pollJob = useCallback(async (jobId: string) => {
    if (!mountedRef.current) return;
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    try {
      const latest = await ingestionService.getJob(jobId);
      if (!mountedRef.current) return;
      setJob(latest);
      if (
        latest.status === "queued" ||
        latest.status === "running" ||
        latest.status === "cancellation_requested"
      ) {
        pollTimerRef.current = setTimeout(() => void pollJob(jobId), 1000);
      }
    } catch (err) {
      if (!mountedRef.current) return;
      setError(err instanceof Error ? err.message : "Failed to track ingestion job.");
    }
  }, []);

  useEffect(() => {
    if (initialJobId) {
      void pollJob(initialJobId);
    }
  }, [initialJobId, pollJob]);

  function validateAndSetFile(file: File | undefined) {
    setFileError(null);
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".zip")) {
      setFileError("Only .zip archives are accepted.");
      return;
    }
    if (file.size > 50 * 1024 * 1024) {
      setFileError("Archive exceeds the 50 MB upload limit.");
      return;
    }
    setSelectedFile(file);
  }

  function onFileInput(e: ChangeEvent<HTMLInputElement>) {
    validateAndSetFile(e.target.files?.[0]);
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    validateAndSetFile(e.dataTransfer.files?.[0]);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!projectId) {
      setError("Please select or create a project first.");
      return;
    }
    if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
    setError(null);
    setUploadPercent(null);
    setSubmitting(true);

    try {
      let started: IngestionJob;
      if (tab === "github") {
        started = await ingestionService.startGitHub(projectId, {
          repository_url: repoUrl.trim(),
          branch: branch.trim() || undefined,
        });
      } else {
        if (!selectedFile) {
          setError("Please select a .zip archive to upload.");
          setSubmitting(false);
          return;
        }
        setUploadPercent(0);
        started = await ingestionService.uploadZipWithProgress(
          projectId,
          selectedFile,
          (pct) => {
            if (mountedRef.current) setUploadPercent(pct);
          }
        );
      }
      setJob(started);
      router.replace(`/projects/import?project=${projectId}&job=${started.id}`);
      void pollJob(started.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start ingestion.");
    } finally {
      if (mountedRef.current) setSubmitting(false);
    }
  }

  async function handleCancel() {
    if (!job) return;
    try {
      const updated = await ingestionService.cancelJob(job.id);
      setJob(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel job.");
    }
  }

  async function handleRetry() {
    if (!job) return;
    try {
      const updated = await ingestionService.retryJob(job.id);
      setJob(updated);
      void pollJob(updated.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to retry job.");
    }
  }

  const isActive =
    job?.status === "queued" ||
    job?.status === "running" ||
    job?.status === "cancellation_requested";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Import Repository"
        description="Import a public GitHub repository or upload a ZIP archive to build an immutable snapshot."
        actions={
          <Link href="/projects">
            <Button variant="outline" size="sm">
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Back to projects</span>
            </Button>
          </Link>
        }
      />

      <div className="flex gap-2 border-b border-border" role="tablist" aria-label="Import source">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "github"}
          onClick={() => setTab("github")}
          className={`flex items-center gap-2 border-b-2 px-4 py-2.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
            tab === "github"
              ? "border-accent text-accent"
              : "border-transparent text-muted hover:text-foreground"
          }`}
        >
          <GitBranch className="h-3.5 w-3.5" />
          GitHub Repository
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "zip"}
          onClick={() => setTab("zip")}
          className={`flex items-center gap-2 border-b-2 px-4 py-2.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
            tab === "zip"
              ? "border-accent text-accent"
              : "border-transparent text-muted hover:text-foreground"
          }`}
        >
          <FileArchive className="h-3.5 w-3.5" />
          ZIP Upload
        </button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>{tab === "github" ? "Import Public GitHub Repo" : "Upload ZIP Archive"}</CardTitle>
          <CardDescription>
            Limits: 50 MB ZIP upload · 200 MB extracted · 10,000 files · 10 MB per file · 180s timeout
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            {error ? <Alert variant="error">{error}</Alert> : null}

            <div className="space-y-1.5">
              <Label htmlFor="import-project">Target Project</Label>
              {loadingProjects ? (
                <p className="text-xs text-muted">Loading projects...</p>
              ) : projects.length === 0 ? (
                <Alert variant="info">
                  Create a project in{" "}
                  <Link href="/projects" className="font-semibold underline">
                    Projects
                  </Link>{" "}
                  before importing a repository.
                </Alert>
              ) : (
                <select
                  id="import-project"
                  value={projectId}
                  onChange={(e) => setProjectId(e.target.value)}
                  className="flex h-9 w-full rounded-md border border-border bg-card px-3 text-sm text-foreground focus-visible:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/30"
                  disabled={submitting || isActive}
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              )}
            </div>

            {tab === "github" ? (
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="gh-url">Public GitHub URL</Label>
                  <Input
                    id="gh-url"
                    placeholder="https://github.com/owner/repository"
                    value={repoUrl}
                    onChange={(e) => setRepoUrl(e.target.value)}
                    disabled={submitting || isActive}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="gh-branch">Branch (optional)</Label>
                  <Input
                    id="gh-branch"
                    placeholder="default branch"
                    value={branch}
                    onChange={(e) => setBranch(e.target.value)}
                    disabled={submitting || isActive}
                  />
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                <div
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={onDrop}
                  className="flex flex-col items-center justify-center rounded-md border border-dashed border-border bg-surface p-8 text-center"
                >
                  <Upload className="mb-2 h-6 w-6 text-muted" aria-hidden="true" />
                  <p className="text-xs font-medium text-foreground">
                    Drag &amp; drop a .zip archive here
                  </p>
                  <p className="mt-1 text-[11px] text-muted">
                    Protected against ZIP bombs, symlinks, path traversal, and duplicates on the backend.
                  </p>
                  <label className="mt-3 cursor-pointer rounded-md border border-border bg-card px-3 py-1.5 text-xs font-medium text-foreground hover:bg-surface-hover focus-within:ring-2 focus-within:ring-accent">
                    Choose .zip file
                    <input
                      type="file"
                      accept=".zip,application/zip"
                      className="sr-only"
                      onChange={onFileInput}
                      disabled={submitting || isActive}
                    />
                  </label>
                </div>
                {fileError ? <Alert variant="error">{fileError}</Alert> : null}
                {selectedFile ? (
                  <div className="flex items-center justify-between rounded-md border border-border bg-surface px-3 py-2 text-xs">
                    <span className="truncate font-mono text-foreground">
                      {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setSelectedFile(null)}
                      aria-label="Remove selected file"
                      disabled={submitting || isActive}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-critical" />
                    </Button>
                  </div>
                ) : null}
              </div>
            )}

            {uploadPercent !== null && submitting ? (
              <div className="space-y-1">
                <div className="flex justify-between text-[11px] text-muted">
                  <span>Upload progress</span>
                  <span className="font-mono">{uploadPercent}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded bg-surface">
                  <div
                    className="h-full bg-accent transition-[width]"
                    style={{ width: `${uploadPercent}%` }}
                  />
                </div>
              </div>
            ) : null}

            <div className="flex justify-end border-t border-border pt-4">
              <Button
                type="submit"
                disabled={submitting || isActive || projects.length === 0}
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Starting ingestion...</span>
                  </>
                ) : (
                  <span>Start Repository Ingestion</span>
                )}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {job ? (
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-sm">Ingestion Job Progress</CardTitle>
              <CardDescription className="font-mono text-[11px]">
                {job.id}
              </CardDescription>
            </div>
            <Badge
              variant={
                job.status === "completed"
                  ? "success"
                  : job.status === "failed" || job.status === "cancelled"
                  ? "error"
                  : "info"
              }
            >
              {isActive ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
              {job.status === "completed" ? <CheckCircle2 className="h-3 w-3" /> : null}
              {job.status === "failed" ? <XCircle className="h-3 w-3" /> : null}
              <span>{job.status}</span>
            </Badge>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex flex-wrap justify-between gap-2">
              <span className="text-muted">
                Stage: <strong className="text-foreground">{STAGE_LABELS[job.stage] ?? job.stage}</strong>
              </span>
              <span className="font-mono text-muted">
                {job.total_files !== null
                  ? `${job.processed_files} / ${job.total_files} files`
                  : "Processing..."}
              </span>
            </div>

            {job.error_message ? (
              <Alert variant="error">
                <strong>{job.error_code ?? "error"}:</strong> {job.error_message}
              </Alert>
            ) : null}

            <div className="flex flex-wrap gap-2 pt-1">
              {isActive ? (
                <Button variant="outline" size="sm" onClick={handleCancel}>
                  Cancel ingestion
                </Button>
              ) : null}
              {(job.status === "failed" || job.status === "cancelled") &&
              job.retry_count < job.max_retries ? (
                <Button variant="outline" size="sm" onClick={handleRetry}>
                  <RotateCcw className="h-3.5 w-3.5" />
                  <span>Retry ({job.retry_count}/{job.max_retries})</span>
                </Button>
              ) : null}
              {job.status === "completed" && job.snapshot_id ? (
                <Link href={`/projects/${job.project_id}?snapshot=${job.snapshot_id}`}>
                  <Button size="sm">Open repository explorer →</Button>
                </Link>
              ) : null}
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

export default function ImportRepositoryPage() {
  return (
    <AppShell>
      <Suspense fallback={<p className="text-xs text-muted">Loading importer...</p>}>
        <ImportContent />
      </Suspense>
    </AppShell>
  );
}
