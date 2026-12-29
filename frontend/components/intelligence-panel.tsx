"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, Play, Search } from "lucide-react";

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
import { intelligenceService } from "@/services/intelligence-service";
import type {
  ApiEndpointDTO,
  CodeSymbol,
  IntelligenceSummary,
  ParsingDiagnosticDTO,
} from "@/types/intelligence";

export function IntelligencePanel({
  snapshotId,
  onSelectSymbol,
}: {
  snapshotId: string;
  onSelectSymbol?: (fileId: string, startLine: number, endLine: number) => void;
}) {
  const [summary, setSummary] = useState<IntelligenceSummary | null>(null);
  const [symbols, setSymbols] = useState<CodeSymbol[]>([]);
  const [endpoints, setEndpoints] = useState<ApiEndpointDTO[]>([]);
  const [diagnostics, setDiagnostics] = useState<ParsingDiagnosticDTO[]>([]);
  const [tab, setTab] = useState<"symbols" | "endpoints" | "diagnostics">("symbols");
  const [search, setSearch] = useState("");
  const [symType, setSymType] = useState("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (pollRef.current) clearTimeout(pollRef.current);
    };
  }, []);

  const loadAll = useCallback(async () => {
    try {
      const [sum, ep, diag] = await Promise.all([
        intelligenceService.summary(snapshotId),
        intelligenceService.listEndpoints(snapshotId),
        intelligenceService.listDiagnostics(snapshotId),
      ]);
      if (!mountedRef.current) return;
      setSummary(sum);
      setEndpoints(ep);
      setDiagnostics(diag);
      const isActive =
        sum.latest_job?.status === "queued" ||
        sum.latest_job?.status === "running";
      setRunning(Boolean(isActive));
      if (isActive) {
        if (pollRef.current) clearTimeout(pollRef.current);
        pollRef.current = setTimeout(() => void loadAll(), 1000);
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "Failed to load intelligence summary.");
      }
    }
  }, [snapshotId]);

  useEffect(() => {
    void loadAll();
    return () => {
      if (pollRef.current) {
        clearTimeout(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [loadAll]);

  useEffect(() => {
    let active = true;
    intelligenceService
      .listSymbols(snapshotId, {
        search: search.trim() || undefined,
        symbol_type: symType || undefined,
      })
      .then((res) => {
        if (active) setSymbols(res.items);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [snapshotId, search, symType, summary?.total_symbols]);

  async function handleRun() {
    setError(null);
    setRunning(true);
    try {
      await intelligenceService.start(snapshotId);
      void loadAll();
    } catch (err) {
      setRunning(false);
      setError(err instanceof Error ? err.message : "Failed to start intelligence job.");
    }
  }

  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
        <div>
          <CardTitle className="text-sm">Repository Intelligence (Tree-sitter + NetworkX)</CardTitle>
          <CardDescription>
            Deterministic AST symbols, API endpoints, and parsing diagnostics (not AI bug findings).
          </CardDescription>
        </div>
        <Button size="sm" onClick={handleRun} disabled={running}>
          {running ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>Analyzing...</span>
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" />
              <span>{summary?.latest_job ? "Re-run Intelligence" : "Run Intelligence"}</span>
            </>
          )}
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        {error ? <Alert variant="error">{error}</Alert> : null}

        {summary ? (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6 text-center text-xs">
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-accent">{summary.parsed_files}</p>
              <p className="text-[10px] text-muted">Parsed</p>
            </div>
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-foreground">{summary.total_symbols}</p>
              <p className="text-[10px] text-muted">Symbols</p>
            </div>
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-foreground">{summary.classes_count}</p>
              <p className="text-[10px] text-muted">Classes/Types</p>
            </div>
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-foreground">{summary.methods_count + summary.functions_count}</p>
              <p className="text-[10px] text-muted">Methods/Funcs</p>
            </div>
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-accent">{summary.endpoints_count}</p>
              <p className="text-[10px] text-muted">API Endpoints</p>
            </div>
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-muted">{summary.relationships_count}</p>
              <p className="text-[10px] text-muted">Graph Edges</p>
            </div>
          </div>
        ) : null}

        <div className="flex gap-2 border-b border-border text-xs">
          {(["symbols", "endpoints", "diagnostics"] as const).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`border-b-2 px-3 py-2 font-medium capitalize ${
                tab === key ? "border-accent text-accent" : "border-transparent text-muted hover:text-foreground"
              }`}
            >
              {key} ({key === "symbols" ? summary?.total_symbols ?? 0 : key === "endpoints" ? endpoints.length : diagnostics.length})
            </button>
          ))}
        </div>

        {tab === "symbols" ? (
          <div className="space-y-3">
            <div className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted" />
                <Input
                  aria-label="Search symbols"
                  placeholder="Search symbol name..."
                  className="h-8 pl-8 text-xs"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
              <select
                aria-label="Filter symbol type"
                value={symType}
                onChange={(e) => setSymType(e.target.value)}
                className="h-8 rounded-md border border-border bg-card px-2.5 text-xs text-foreground"
              >
                <option value="">Type: All</option>
                <option value="class">Class</option>
                <option value="interface">Interface</option>
                <option value="method">Method</option>
                <option value="function">Function</option>
                <option value="react_component">React Component</option>
              </select>
            </div>
            {symbols.length === 0 ? (
              <p className="text-xs text-muted">No symbols extracted yet. Click &ldquo;Run Intelligence&rdquo; above.</p>
            ) : (
              <div className="max-h-64 overflow-y-auto rounded border border-border">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-surface text-muted">
                    <tr>
                      <th className="px-3 py-1.5 font-medium">Name</th>
                      <th className="px-3 py-1.5 font-medium">Type</th>
                      <th className="px-3 py-1.5 font-medium">File:Line</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {symbols.map((s) => (
                      <tr
                        key={s.id}
                        className="cursor-pointer hover:bg-surface-hover"
                        onClick={() => onSelectSymbol?.(s.source_file_id, s.start_line, s.end_line)}
                      >
                        <td className="px-3 py-1.5 font-mono font-medium text-foreground">{s.name}</td>
                        <td className="px-3 py-1.5"><Badge variant="neutral">{s.symbol_type}</Badge></td>
                        <td className="px-3 py-1.5 font-mono text-[11px] text-muted">
                          {s.relative_path}:{s.start_line}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ) : null}

        {tab === "endpoints" ? (
          endpoints.length === 0 ? (
            <p className="text-xs text-muted">No API endpoints detected in this snapshot.</p>
          ) : (
            <div className="max-h-64 overflow-y-auto rounded border border-border">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-surface text-muted">
                  <tr>
                    <th className="px-3 py-1.5 font-medium">Method</th>
                    <th className="px-3 py-1.5 font-medium">Route</th>
                    <th className="px-3 py-1.5 font-medium">Framework</th>
                    <th className="px-3 py-1.5 font-medium">Location</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {endpoints.map((ep) => (
                    <tr
                      key={ep.id}
                      className="cursor-pointer hover:bg-surface-hover"
                      onClick={() => onSelectSymbol?.(ep.source_file_id, ep.start_line, ep.end_line)}
                    >
                      <td className="px-3 py-1.5"><Badge variant="accent">{ep.http_method}</Badge></td>
                      <td className="px-3 py-1.5 font-mono text-foreground">{ep.route_pattern}</td>
                      <td className="px-3 py-1.5 text-muted">{ep.framework}</td>
                      <td className="px-3 py-1.5 font-mono text-[11px] text-muted">{ep.relative_path}:{ep.start_line}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : null}

        {tab === "diagnostics" ? (
          diagnostics.length === 0 ? (
            <p className="text-xs text-muted">No parsing diagnostics reported.</p>
          ) : (
            <ul className="max-h-64 space-y-1.5 overflow-y-auto text-xs">
              {diagnostics.map((d) => (
                <li key={d.id} className="rounded border border-border bg-surface px-3 py-2">
                  <span className="font-mono text-[11px] text-muted">{d.relative_path}:{d.start_line}</span>
                  <p className="text-foreground">{d.message}</p>
                </li>
              ))}
            </ul>
          )
        ) : null}
      </CardContent>
    </Card>
  );
}
