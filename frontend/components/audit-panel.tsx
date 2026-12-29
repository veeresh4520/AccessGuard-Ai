"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Play, RefreshCw, ShieldAlert, Square } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { auditService } from "@/services/audit-service";
import type { AgentRunDTO, AuditDTO, FindingDTO, LLMStatusDTO } from "@/types/audit-engine";

const ACTIVE_STATES = new Set([
  "queued",
  "planning",
  "scanning",
  "analyzing",
  "reviewing",
  "cancellation_requested",
]);

function severityVariant(sev: string): "error" | "warning" | "info" | "neutral" {
  if (sev === "critical") return "error";
  if (sev === "high" || sev === "medium") return "warning";
  if (sev === "low") return "info";
  return "neutral";
}

export function AuditPanel({ projectId, snapshotId }: { projectId: string; snapshotId: string }) {
  const [llm, setLlm] = useState<LLMStatusDTO | null>(null);
  const [audit, setAudit] = useState<AuditDTO | null>(null);
  const [agents, setAgents] = useState<AgentRunDTO[]>([]);
  const [findings, setFindings] = useState<FindingDTO[]>([]);
  const [selected, setSelected] = useState<FindingDTO | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reqSeqRef = useRef(0);

  const loadSnapshotState = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    try {
      const [llmRes, audits] = await Promise.all([
        auditService.getLlmStatus().catch(() => null),
        auditService.listProjectAudits(projectId),
      ]);
      if (seq !== reqSeqRef.current) return;
      setLlm(llmRes);
      const latest = audits.find((a) => a.snapshot_id === snapshotId) ?? null;
      setAudit(latest);
      if (latest) {
        const [ag, fd] = await Promise.all([
          auditService.getAgents(latest.id),
          auditService.getFindings(latest.id),
        ]);
        if (seq !== reqSeqRef.current) return;
        setAgents(ag);
        setFindings(fd);
      } else {
        setAgents([]);
        setFindings([]);
        setSelected(null);
      }
    } catch (e) {
      if (seq !== reqSeqRef.current) return;
      setError(e instanceof Error ? e.message : "Failed to load audit status.");
    }
  }, [projectId, snapshotId]);

  useEffect(() => {
    setAudit(null);
    setAgents([]);
    setFindings([]);
    setSelected(null);
    setError(null);
    void loadSnapshotState();
  }, [snapshotId, loadSnapshotState]);

  useEffect(() => {
    if (!audit || !ACTIVE_STATES.has(audit.status)) return;
    timerRef.current = setTimeout(() => {
      void loadSnapshotState();
    }, 1500);
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [audit, loadSnapshotState]);

  async function handleStart(useLlm: boolean) {
    setBusy(true);
    setError(null);
    try {
      const started = await auditService.startAudit(snapshotId, { use_llm: useLlm, run_scanners: true });
      setAudit(started);
      setFindings([]);
      setSelected(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start audit.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCancel() {
    if (!audit) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await auditService.cancelAudit(audit.id);
      setAudit(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to cancel audit.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRetry() {
    if (!audit) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await auditService.retryAudit(audit.id);
      setAudit(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to retry audit.");
    } finally {
      setBusy(false);
    }
  }

  const running = Boolean(audit && ACTIVE_STATES.has(audit.status));

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2 text-base">
            <ShieldAlert className="h-4 w-4 text-accent" />
            Multi-Agent Audit Engine
          </CardTitle>
          <CardDescription>
            Real LangGraph pipeline combining deterministic scanners, Tree-sitter/RAG context, and optional LLM agents.
          </CardDescription>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {running ? (
            <Button size="sm" variant="outline" onClick={handleCancel} disabled={busy}>
              <Square className="mr-1.5 h-3.5 w-3.5" />
              Cancel
            </Button>
          ) : (
            <>
              <Button size="sm" onClick={() => handleStart(true)} disabled={busy}>
                <Play className="mr-1.5 h-3.5 w-3.5" />
                Run Audit
              </Button>
              {audit && ["failed", "partial", "cancelled"].includes(audit.status) ? (
                <Button size="sm" variant="outline" onClick={handleRetry} disabled={busy}>
                  <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                  Retry
                </Button>
              ) : null}
            </>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {error ? <Alert variant="error">{error}</Alert> : null}

        <div className="flex flex-wrap items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 text-xs">
          <span className="font-medium text-foreground">LLM Provider:</span>
          <Badge variant={llm?.configured ? "success" : "neutral"}>
            {llm ? `${llm.provider}${llm.model ? ` / ${llm.model}` : ""}` : "loading..."}
          </Badge>
          {llm?.is_cloud && !llm.cloud_transfer_allowed ? (
            <Badge variant="warning">Cloud transfer disabled</Badge>
          ) : null}
          {audit ? (
            <>
              <span className="ml-auto font-medium text-foreground">Status:</span>
              <Badge variant={audit.status === "completed" ? "success" : audit.status === "failed" ? "error" : "neutral"}>
                {audit.status} ({audit.stage})
              </Badge>
            </>
          ) : null}
        </div>

        {audit?.error_message ? (
          <Alert variant="info">{audit.error_message}</Alert>
        ) : null}

        {audit ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-md border border-border bg-background p-3">
              <div className="text-[11px] text-muted">Validated Findings</div>
              <div className="mt-1 text-lg font-semibold text-foreground">{audit.total_findings}</div>
            </div>
            <div className="rounded-md border border-border bg-background p-3">
              <div className="text-[11px] text-muted">Candidates / Rejected</div>
              <div className="mt-1 text-lg font-semibold text-foreground">
                {audit.total_candidate_findings} / {audit.rejected_findings}
              </div>
            </div>
            <div className="rounded-md border border-border bg-background p-3">
              <div className="text-[11px] text-muted">LLM Tokens</div>
              <div className="mt-1 text-lg font-semibold text-foreground">{audit.total_tokens}</div>
            </div>
            <div className="rounded-md border border-border bg-background p-3">
              <div className="text-[11px] text-muted">LLM Requests</div>
              <div className="mt-1 text-lg font-semibold text-foreground">{audit.total_requests}</div>
            </div>
          </div>
        ) : (
          <p className="text-xs text-muted">No audits have been run on this snapshot yet.</p>
        )}

        {agents.length > 0 ? (
          <div className="space-y-1.5">
            <h4 className="text-xs font-semibold text-foreground">Agent Runs</h4>
            <div className="grid gap-1.5 sm:grid-cols-2">
              {agents.map((ag) => (
                <div
                  key={ag.id}
                  className="flex items-center justify-between rounded border border-border bg-background px-2.5 py-1.5 text-xs"
                >
                  <span className="font-mono text-foreground">
                    {ag.agent_name} ({ag.prompt_version})
                  </span>
                  <span className="text-muted">
                    {ag.status} · {ag.findings_count} findings
                  </span>
                </div>
              ))}
            </div>
          </div>
        ) : null}

        {findings.length > 0 ? (
          <div className="space-y-2">
            <h4 className="text-xs font-semibold text-foreground">Real Findings ({findings.length})</h4>
            <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
              {findings.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setSelected(selected?.id === f.id ? null : f)}
                  className="w-full rounded-md border border-border bg-background p-2.5 text-left transition-colors hover:bg-surface-hover"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={severityVariant(f.severity)}>{f.severity}</Badge>
                    <Badge variant="neutral">{f.evidence_status}</Badge>
                    <span className="text-xs font-medium text-foreground">{f.title}</span>
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-muted">
                    {f.relative_path}:{f.start_line}-{f.end_line} · {f.agent_name}
                  </div>
                  {selected?.id === f.id ? (
                    <div className="mt-2 space-y-2 border-t border-border pt-2 text-xs text-foreground">
                      <pre className="overflow-x-auto rounded bg-surface p-2 font-mono text-[11px]">
                        {f.original_excerpt}
                      </pre>
                      {f.root_cause ? <p><strong>Root cause:</strong> {f.root_cause}</p> : null}
                      {f.suggested_fix ? <p><strong>Suggested fix:</strong> {f.suggested_fix}</p> : null}
                      <p className="text-[11px] text-muted">{f.limitations}</p>
                    </div>
                  ) : null}
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
