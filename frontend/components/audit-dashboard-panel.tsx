"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Download, GitCompare, Search, ShieldCheck } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { CodeViewer } from "@/components/code/code-viewer";
import { DiffViewer } from "@/components/code/diff-viewer";
import { PatchReviewPanel } from "@/components/patch-review-panel";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { auditService } from "@/services/audit-service";
import type {
  AuditComparisonDTO,
  AuditDTO,
  AuditSummaryDTO,
  FindingDTO,
  FindingSourceSliceDTO,
  TriageEventDTO,
} from "@/types/audit-engine";

const SEV_COLORS: Record<string, string> = {
  critical: "#B42318",
  high: "#C2410C",
  medium: "#A16207",
  low: "#5C6C75",
  informational: "#00684A",
};

function sevBadge(sev: string): "error" | "warning" | "info" | "neutral" {
  if (sev === "critical") return "error";
  if (sev === "high" || sev === "medium") return "warning";
  if (sev === "low") return "info";
  return "neutral";
}

export function AuditDashboardPanel({
  projectId,
  snapshotId,
}: {
  projectId: string;
  snapshotId: string;
}) {
  const [audits, setAudits] = useState<AuditDTO[]>([]);
  const [selectedAuditId, setSelectedAuditId] = useState<string>("");
  const [compareAuditId, setCompareAuditId] = useState<string>("");
  const [summary, setSummary] = useState<AuditSummaryDTO | null>(null);
  const [comparison, setComparison] = useState<AuditComparisonDTO | null>(null);

  // Server-side explorer filters & pagination
  const [searchInput, setSearchInput] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [severity, setSeverity] = useState("");
  const [triageFilter, setTriageFilter] = useState("");
  const [evidenceFilter, setEvidenceFilter] = useState("");
  const [sortBy, setSortBy] = useState("severity");
  const [offset, setOffset] = useState(0);
  const limit = 15;

  const [findings, setFindings] = useState<FindingDTO[]>([]);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [selectedFinding, setSelectedFinding] = useState<FindingDTO | null>(null);
  const [sourceSlice, setSourceSlice] = useState<FindingSourceSliceDTO | null>(null);
  const [triageHistory, setTriageHistory] = useState<TriageEventDTO[]>([]);
  const [triageStatus, setTriageStatus] = useState("acknowledged");
  const [triageReason, setTriageReason] = useState("");
  const [triageNotes, setTriageNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const searchSeqRef = useRef(0);
  const detailSeqRef = useRef(0);
  const auditsSeqRef = useRef(0);
  const summarySeqRef = useRef(0);
  const compareSeqRef = useRef(0);
  const manuallySelectedRef = useRef(false);

  // Debounce search query (300ms)
  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedQuery(searchInput);
      setOffset(0);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  // Load project audits
  const loadAudits = useCallback(async () => {
    const seq = ++auditsSeqRef.current;
    try {
      const list = await auditService.listProjectAudits(projectId);
      if (seq !== auditsSeqRef.current) return;
      const scoped = list.filter((a) => a.snapshot_id === snapshotId);
      setAudits(scoped);
      const match = scoped[0] ?? null;
      if (match) setSelectedAuditId((prev) => manuallySelectedRef.current && scoped.some((a) => a.id === prev) ? prev : match.id);
    } catch (e) {
      if (seq !== auditsSeqRef.current) return;
      setError(e instanceof Error ? e.message : "Failed to load audit history.");
    }
  }, [projectId, snapshotId]);

  useEffect(() => {
    manuallySelectedRef.current = false;
    setSelectedAuditId("");
    setCompareAuditId("");
    setSummary(null);
    setFindings([]);
    setTotal(0);
    setHasMore(false);
    setSelectedFinding(null);
    setSourceSlice(null);
    setTriageHistory([]);
    setComparison(null);
    setError(null);
    void loadAudits();
  }, [projectId, snapshotId, loadAudits]);

  const loadSummary = useCallback(async (auditId: string) => {
    const seq = ++summarySeqRef.current;
    try {
      const res = await auditService.getSummary(auditId);
      if (seq !== summarySeqRef.current) return;
      setSummary(res);
    } catch (e) {
      if (seq !== summarySeqRef.current) return;
      setError(e instanceof Error ? e.message : "Failed to load audit summary.");
    }
  }, []);

  const loadFindings = useCallback(async () => {
    if (!selectedAuditId) return;
    const seq = ++searchSeqRef.current;
    try {
      const res = await auditService.searchFindings(selectedAuditId, {
        q: debouncedQuery,
        severity,
        triage_status: triageFilter,
        evidence_status: evidenceFilter,
        sort_by: sortBy,
        limit,
        offset,
      });
      if (seq !== searchSeqRef.current) return;
      setFindings(res.items);
      setTotal(res.total);
      setHasMore(res.has_more);
    } catch (e) {
      if (seq !== searchSeqRef.current) return;
      setError(e instanceof Error ? e.message : "Failed to search findings.");
    }
  }, [selectedAuditId, debouncedQuery, severity, triageFilter, evidenceFilter, sortBy, offset]);

  useEffect(() => {
    if (!selectedAuditId) return;
    const summarySeq = summarySeqRef;
    const searchSeq = searchSeqRef;
    void loadSummary(selectedAuditId);
    void loadFindings();
    return () => { summarySeq.current++; searchSeq.current++; };
  }, [selectedAuditId, loadSummary, loadFindings]);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      await loadAudits();
      if (cancelled) return;
      if (selectedAuditId) await Promise.all([loadSummary(selectedAuditId), loadFindings()]);
      if (!cancelled) timer = setTimeout(poll, 5000);
    }
    timer = setTimeout(poll, 5000);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [loadAudits, loadSummary, loadFindings, selectedAuditId]);

  async function openFinding(f: FindingDTO) {
    const seq = ++detailSeqRef.current;
    setSelectedFinding(f);
    setTriageStatus(f.triage_status);
    setTriageReason("");
    setTriageNotes("");
    setSourceSlice(null);
    setTriageHistory([]);
    try {
      const [src, hist] = await Promise.all([
        auditService.getFindingSource(f.id, 20),
        auditService.getTriageHistory(f.id),
      ]);
      if (seq !== detailSeqRef.current) return;
      setSourceSlice(src);
      setTriageHistory(hist);
    } catch (e) {
      if (seq !== detailSeqRef.current) return;
      setError(e instanceof Error ? e.message : "Failed to load finding source.");
    }
  }

  async function handleSaveTriage() {
    if (!selectedFinding) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await auditService.updateTriage(selectedFinding.id, {
        status: triageStatus,
        reason: triageReason,
        notes: triageNotes,
        expected_version: selectedFinding.triage_version,
      });
      setSelectedFinding(updated);
      const hist = await auditService.getTriageHistory(updated.id);
      setTriageHistory(hist);
      await Promise.all([loadFindings(), loadSummary(selectedAuditId)]);
      setTriageReason("");
      setTriageNotes("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to update triage status.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCompare() {
    if (!selectedAuditId || !compareAuditId) return;
    const seq = ++compareSeqRef.current;
    setBusy(true);
    setError(null);
    try {
      const res = await auditService.compareAudits(compareAuditId, selectedAuditId);
      if (seq !== compareSeqRef.current) return;
      setComparison(res);
    } catch (e) {
      if (seq !== compareSeqRef.current) return;
      setError(e instanceof Error ? e.message : "Failed to compare audits.");
    } finally {
      if (seq === compareSeqRef.current) setBusy(false);
    }
  }

  const severityChartData = summary
    ? Object.entries(summary.by_severity).map(([name, count]) => ({ name, count }))
    : [];

  if (audits.length === 0) {
    return null;
  }

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2 text-base">
            <ShieldCheck className="h-4 w-4 text-accent" />
            Findings Intelligence &amp; Triage Dashboard
          </CardTitle>
          <CardDescription>
            Real PostgreSQL-aggregated metrics, exact immutable snapshot source, triage workflow, comparison, and escaped reports.
          </CardDescription>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select audit"
            value={selectedAuditId}
            onChange={(e) => {
              manuallySelectedRef.current = true;
              setSelectedAuditId(e.target.value);
              setOffset(0);
              setSelectedFinding(null);
              setComparison(null);
            }}
            className="h-8 rounded-md border border-border bg-background px-2 font-mono text-xs text-foreground"
          >
            {audits.map((a) => (
              <option key={a.id} value={a.id}>
                {a.status} · {a.total_findings} findings · {a.id.slice(0, 8)}
              </option>
            ))}
          </select>
          {selectedAuditId ? (
            <>
              <a
                href={auditService.getReportUrl(selectedAuditId, "json")}
                className="inline-flex h-8 items-center gap-1 rounded-md border border-border bg-card px-2.5 text-xs font-medium text-foreground hover:bg-surface-hover"
              >
                <Download className="h-3.5 w-3.5" />
                JSON
              </a>
              <a
                href={auditService.getReportUrl(selectedAuditId, "html")}
                className="inline-flex h-8 items-center gap-1 rounded-md border border-border bg-card px-2.5 text-xs font-medium text-foreground hover:bg-surface-hover"
              >
                <Download className="h-3.5 w-3.5" />
                HTML
              </a>
            </>
          ) : null}
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {error ? <Alert variant="error">{error}</Alert> : null}

        {summary ? (
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="grid grid-cols-2 gap-2 lg:col-span-2">
              <div className="rounded-md border border-border bg-background p-3">
                <div className="text-[11px] text-muted">Total Reviewed Findings</div>
                <div className="mt-1 text-xl font-semibold text-foreground">{summary.total_findings}</div>
              </div>
              <div className="rounded-md border border-border bg-background p-3">
                <div className="text-[11px] text-muted">Candidates / Rejected</div>
                <div className="mt-1 text-xl font-semibold text-foreground">
                  {summary.total_candidate_findings} / {summary.rejected_findings}
                </div>
              </div>
              <div className="rounded-md border border-border bg-background p-3">
                <div className="text-[11px] text-muted">LLM Provider / Tokens</div>
                <div className="mt-1 text-sm font-medium text-foreground">
                  {summary.llm_provider} · {summary.token_usage.total_tokens} tok
                </div>
              </div>
              <div className="rounded-md border border-border bg-background p-3">
                <div className="text-[11px] text-muted">Audit Duration</div>
                <div className="mt-1 text-sm font-medium text-foreground">
                  {summary.duration_ms ? `${Math.round(summary.duration_ms)} ms` : "—"}
                </div>
              </div>
              <p className="col-span-2 text-[11px] text-muted">{summary.disclaimer}</p>
            </div>

            <div className="h-44 rounded-md border border-border bg-background p-2">
              {severityChartData.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={severityChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#D5DAD3" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#5C6C75" }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#5C6C75" }} />
                    <Tooltip />
                    <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                      {severityChartData.map((entry) => (
                        <Cell key={entry.name} fill={SEV_COLORS[entry.name] ?? "#00684A"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-muted">
                  No severity counts recorded.
                </div>
              )}
            </div>
          </div>
        ) : null}

        {/* Server-side Issue Explorer Filters */}
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted" />
            <Input
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search title, path, cause, fingerprint..."
              className="pl-8 text-xs"
            />
          </div>
          <select
            aria-label="Filter severity"
            value={severity}
            onChange={(e) => {
              setSeverity(e.target.value);
              setOffset(0);
            }}
            className="h-9 rounded-md border border-border bg-background px-2 text-xs text-foreground"
          >
            <option value="">All severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
            <option value="informational">Informational</option>
          </select>
          <select
            aria-label="Filter triage status"
            value={triageFilter}
            onChange={(e) => {
              setTriageFilter(e.target.value);
              setOffset(0);
            }}
            className="h-9 rounded-md border border-border bg-background px-2 text-xs text-foreground"
          >
            <option value="">All triage</option>
            <option value="open">Open</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="dismissed">Dismissed</option>
            <option value="accepted_risk">Accepted risk</option>
            <option value="resolved">User-reported resolved</option>
          </select>
          <select
            aria-label="Sort findings"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="h-9 rounded-md border border-border bg-background px-2 text-xs text-foreground"
          >
            <option value="severity">Sort: Severity</option>
            <option value="location">Sort: File location</option>
            <option value="created_at">Sort: Created time</option>
          </select>
        </div>

        {/* Findings List + Detail Inspector */}
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="space-y-2 lg:col-span-5">
            <div className="flex items-center justify-between text-xs text-muted">
              <span>{total} matching findings</span>
              {(searchInput || severity || triageFilter || evidenceFilter) ? (
                <button
                  type="button"
                  onClick={() => {
                    setSearchInput("");
                    setSeverity("");
                    setTriageFilter("");
                    setEvidenceFilter("");
                    setOffset(0);
                  }}
                  className="text-accent hover:underline"
                >
                  Clear filters
                </button>
              ) : null}
            </div>
            <div className="max-h-96 space-y-1.5 overflow-y-auto pr-1">
              {findings.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => void openFinding(f)}
                  className={`w-full rounded-md border p-2.5 text-left transition-colors hover:bg-surface-hover ${
                    selectedFinding?.id === f.id ? "border-accent bg-surface" : "border-border bg-background"
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant={sevBadge(f.severity)}>{f.severity}</Badge>
                    <Badge variant="neutral">{f.triage_status}</Badge>
                  </div>
                  <div className="mt-1 text-xs font-medium text-foreground">{f.title}</div>
                  <div className="mt-0.5 font-mono text-[11px] text-muted">
                    {f.relative_path}:{f.start_line}
                  </div>
                </button>
              ))}
              {findings.length === 0 ? (
                <div className="rounded-md border border-border bg-background p-4 text-center text-xs text-muted">
                  No findings match the current filters.
                </div>
              ) : null}
            </div>
            {total > limit ? (
              <div className="flex items-center justify-between pt-1 text-xs">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={offset === 0}
                  onClick={() => setOffset((o) => Math.max(0, o - limit))}
                >
                  Previous
                </Button>
                <span className="text-muted">
                  {offset + 1}–{Math.min(offset + limit, total)} of {total}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={!hasMore}
                  onClick={() => setOffset((o) => o + limit)}
                >
                  Next
                </Button>
              </div>
            ) : null}
          </div>

          <div className="space-y-3 lg:col-span-7">
            {!selectedFinding ? (
              <div className="flex h-64 items-center justify-center rounded-md border border-border bg-background text-xs text-muted">
                Select a finding to inspect exact immutable snapshot source and update triage.
              </div>
            ) : (
              <div className="space-y-3 rounded-md border border-border bg-background p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={sevBadge(selectedFinding.severity)}>{selectedFinding.severity}</Badge>
                  <Badge variant="neutral">Evidence: {selectedFinding.evidence_status}</Badge>
                  <Badge variant="neutral">Runtime: {selectedFinding.runtime_verification_status}</Badge>
                </div>
                <h4 className="text-sm font-semibold text-foreground">{selectedFinding.title}</h4>
                <p className="font-mono text-[11px] text-muted">
                  {selectedFinding.relative_path}:{selectedFinding.start_line}-{selectedFinding.end_line} ·{" "}
                  {selectedFinding.agent_name} ({selectedFinding.prompt_version})
                </p>

                {sourceSlice?.status === "ok" && sourceSlice.content ? (
                  <CodeViewer
                    filePath={sourceSlice.relative_path}
                    language={sourceSlice.language.toLowerCase()}
                    code={sourceSlice.content}
                    highlightStart={sourceSlice.highlight_start}
                    highlightEnd={sourceSlice.highlight_end}
                    height={220}
                  />
                ) : sourceSlice ? (
                  <Alert variant="info">{sourceSlice.message ?? "Source preview unavailable."}</Alert>
                ) : null}

                {selectedFinding.suggested_code ? (
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 text-xs font-medium text-foreground">
                      <span>Suggested Correction</span>
                      <Badge variant="warning">Unverified</Badge>
                    </div>
                    <DiffViewer
                      filePath={selectedFinding.relative_path}
                      language={sourceSlice?.language?.toLowerCase() ?? "plaintext"}
                      originalCode={selectedFinding.original_excerpt}
                      suggestedCode={selectedFinding.suggested_code}
                      patchId={selectedFinding.id}
                      height={200}
                    />
                  </div>
                ) : null}

                {selectedFinding.root_cause ? (
                  <p className="text-xs text-foreground">
                    <strong>Root cause:</strong> {selectedFinding.root_cause}
                  </p>
                ) : null}

                {/* Transactional Triage Workflow */}
                <div className="space-y-2 border-t border-border pt-3">
                  <div className="text-xs font-semibold text-foreground">
                    Update Triage Status (v{selectedFinding.triage_version})
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <select
                      aria-label="Triage status"
                      value={triageStatus}
                      onChange={(e) => setTriageStatus(e.target.value)}
                      className="h-8 rounded-md border border-border bg-card px-2 text-xs text-foreground"
                    >
                      <option value="open">Open</option>
                      <option value="acknowledged">Acknowledged</option>
                      <option value="dismissed">Dismissed (reason required)</option>
                      <option value="accepted_risk">Accepted risk (reason required)</option>
                      <option value="resolved">User-reported resolved</option>
                    </select>
                    <Input
                      value={triageReason}
                      onChange={(e) => setTriageReason(e.target.value)}
                      placeholder="Reason (required for dismiss/accept risk)"
                      className="h-8 flex-1 text-xs"
                    />
                    <Button size="sm" onClick={handleSaveTriage} disabled={busy}>
                      Save
                    </Button>
                  </div>
                  {triageHistory.length > 0 ? (
                    <div className="space-y-1 pt-1 text-[11px] text-muted">
                      {triageHistory.slice(0, 3).map((ev) => (
                        <div key={ev.id}>
                          {ev.previous_status} → <strong>{ev.new_status}</strong>
                          {ev.reason ? ` (${ev.reason})` : ""}
                        </div>
                      ))}
                    </div>
                  ) : null}
                </div>

                {/* Phase 7 AI-Powered Patch Generation & Human Review */}
                <PatchReviewPanel findingId={selectedFinding.id} />
              </div>
            )}
          </div>
        </div>

        {/* Audit Comparison */}
        {audits.length > 1 ? (
          <div className="space-y-2 border-t border-border pt-4">
            <div className="flex flex-wrap items-center gap-2">
              <GitCompare className="h-4 w-4 text-accent" />
              <span className="text-xs font-semibold text-foreground">Compare Audits</span>
              <select
                aria-label="Baseline audit"
                value={compareAuditId}
                onChange={(e) => setCompareAuditId(e.target.value)}
                className="h-8 rounded-md border border-border bg-background px-2 font-mono text-xs text-foreground"
              >
                <option value="">Select baseline audit...</option>
                {audits
                  .filter((a) => a.id !== selectedAuditId)
                  .map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.status} · {a.total_findings} findings · {a.id.slice(0, 8)}
                    </option>
                  ))}
              </select>
              <Button size="sm" variant="outline" disabled={!compareAuditId || busy} onClick={handleCompare}>
                Compare
              </Button>
            </div>
            {comparison ? (
              <div className="rounded-md border border-border bg-background p-3 text-xs">
                <div className="flex flex-wrap gap-3">
                  <span>Newly detected: <strong>{comparison.counts.newly_detected}</strong></span>
                  <span>Recurring: <strong>{comparison.counts.recurring}</strong></span>
                  <span>Not detected: <strong>{comparison.counts.not_detected}</strong></span>
                </div>
                <p className="mt-1 text-[11px] text-muted">{comparison.uncertainties.join(" ")}</p>
              </div>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
