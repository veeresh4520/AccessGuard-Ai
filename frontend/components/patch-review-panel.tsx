"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, Download, RefreshCw, Wrench, XCircle } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { VerificationPanel } from "@/components/verification-panel";
import { patchService } from "@/services/patch-service";
import type { PatchDTO, PatchJobDTO } from "@/types/patch";

export function PatchReviewPanel({ findingId }: { findingId: string }) {
  const [patches, setPatches] = useState<PatchDTO[]>([]);
  const [selected, setSelected] = useState<PatchDTO | null>(null);
  const [job, setJob] = useState<PatchJobDTO | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const reqSeqRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const loadPatches = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    try {
      const list = await patchService.listForFinding(findingId);
      if (seq !== reqSeqRef.current) return;
      setPatches(list);
      setSelected((prev) => (prev ? list.find((p) => p.id === prev.id) ?? list[0] ?? null : list[0] ?? null));
    } catch (e) {
      if (seq !== reqSeqRef.current) return;
      setError(e instanceof Error ? e.message : "Failed to load patches.");
    }
  }, [findingId]);

  useEffect(() => {
    setPatches([]);
    setSelected(null);
    setJob(null);
    setError(null);
    void loadPatches();
  }, [findingId, loadPatches]);

  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.status)) return;
    let cancelled = false;
    timerRef.current = setTimeout(async () => {
      try {
        const updated = await patchService.getJob(job.id);
        if (cancelled) return;
        setJob(updated);
        if (!["queued", "running"].includes(updated.status)) {
          await loadPatches();
        }
      } catch (e) {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : "Failed to poll patch job.");
      }
    }, 1000);
    return () => {
      cancelled = true;
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [job, loadPatches]);

  async function handleGenerate() {
    setBusy(true);
    setError(null);
    try {
      const j = await patchService.generate(findingId);
      setJob(j);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start patch generation.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReview(decision: "approved" | "rejected") {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await patchService.review(selected.id, decision);
      setSelected(updated);
      await loadPatches();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to submit review.");
    } finally {
      setBusy(false);
    }
  }

  const running = Boolean(job && ["queued", "running"].includes(job.status));

  return (
    <div className="space-y-2 border-t border-border pt-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
          <Wrench className="h-3.5 w-3.5 text-accent" />
          <span>Patch Generation</span>
          {selected ? <Badge variant="neutral">v{selected.version_number}</Badge> : null}
        </div>
        <Button size="sm" variant="outline" disabled={busy || running} onClick={handleGenerate}>
          <RefreshCw className={`mr-1.5 h-3 w-3 ${running ? "animate-spin" : ""}`} />
          {running ? `Generating (${job?.stage})...` : patches.length > 0 ? "Regenerate Fix" : "Generate Fix"}
        </Button>
      </div>

      {error ? <Alert variant="error">{error}</Alert> : null}
      {job?.status === "failed" && job.error_message ? (
        <Alert variant="error">{job.error_message}</Alert>
      ) : null}

      {selected ? (
        <div className="space-y-2 rounded-md border border-border bg-card p-2.5 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge variant={selected.validation_status === "ready_for_review" ? "success" : "warning"}>
              {selected.validation_status}
            </Badge>
            <Badge variant={selected.review_status === "approved" ? "success" : selected.review_status === "rejected" ? "error" : "neutral"}>
              Review: {selected.review_status}
            </Badge>
            <Badge variant="neutral">Runtime: {selected.runtime_verification_status}</Badge>
            <span className="ml-auto font-mono text-[11px] text-muted">
              +{selected.lines_added} / -{selected.lines_removed} ({selected.files_changed_count} file{selected.files_changed_count === 1 ? "" : "s"})
            </span>
          </div>

          {selected.unified_diff ? (
            <pre className="max-h-48 overflow-auto rounded bg-surface p-2 font-mono text-[11px] text-foreground">
              {selected.unified_diff}
            </pre>
          ) : (
            <p className="text-[11px] text-muted">
              No applicable diff generated ({selected.validation_status}).
            </p>
          )}

          {selected.static_validation_json?.errors?.length ? (
            <Alert variant="info">{selected.static_validation_json.errors.join(" ")}</Alert>
          ) : null}

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button size="sm" variant="outline" disabled={busy} onClick={() => void handleReview("approved")}>
              <CheckCircle2 className="mr-1 h-3 w-3 text-verified" />
              Approve
            </Button>
            <Button size="sm" variant="outline" disabled={busy} onClick={() => void handleReview("rejected")}>
              <XCircle className="mr-1 h-3 w-3 text-critical" />
              Reject
            </Button>
            {selected.unified_diff ? (
              <a
                href={patchService.downloadUrl(selected.id)}
                className="inline-flex h-8 items-center gap-1 rounded-md border border-border bg-background px-2.5 text-xs font-medium text-foreground hover:bg-surface-hover"
              >
                <Download className="h-3 w-3" />
                Download .patch
              </a>
            ) : null}
          </div>
          <p className="text-[10px] text-muted">
            Approval records review metadata only — it does not apply the patch or verify runtime correctness.
          </p>
          <VerificationPanel patchId={selected.id} />
        </div>
      ) : (
        <p className="text-[11px] text-muted">No patch generated for this finding yet.</p>
      )}
    </div>
  );
}
