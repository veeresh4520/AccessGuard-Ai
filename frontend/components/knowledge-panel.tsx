"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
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
import { knowledgeService } from "@/services/knowledge-service";
import type { KnowledgeSearchResponse, KnowledgeStatus } from "@/types/knowledge";

export function KnowledgePanel({ snapshotId }: { snapshotId: string }) {
  const [status, setStatus] = useState<KnowledgeStatus | null>(null);
  const [indexing, setIndexing] = useState(false);
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"semantic" | "keyword" | "hybrid">("hybrid");
  const [topK, setTopK] = useState(5);
  const [useGraph, setUseGraph] = useState(true);
  const [searching, setSearching] = useState(false);
  const [results, setResults] = useState<KnowledgeSearchResponse | null>(null);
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

  const loadStatus = useCallback(async () => {
    try {
      const s = await knowledgeService.status(snapshotId);
      if (!mountedRef.current) return;
      setStatus(s);
      const active =
        s.latest_job?.status === "queued" ||
        s.latest_job?.status === "running" ||
        s.latest_job?.status === "cancellation_requested";
      setIndexing(Boolean(active));
      if (active) {
        if (pollRef.current) clearTimeout(pollRef.current);
        pollRef.current = setTimeout(() => void loadStatus(), 1000);
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "Failed to load knowledge index status.");
      }
    }
  }, [snapshotId]);

  useEffect(() => {
    setResults(null);
    setError(null);
    setStatus(null);
    void loadStatus();
    return () => {
      if (pollRef.current) {
        clearTimeout(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [loadStatus]);

  async function handleIndex() {
    setError(null);
    setIndexing(true);
    try {
      await knowledgeService.startIndex(snapshotId);
      void loadStatus();
    } catch (err) {
      setIndexing(false);
      setError(err instanceof Error ? err.message : "Failed to start knowledge indexing.");
    }
  }

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setError(null);
    setSearching(true);
    try {
      const res = await knowledgeService.search(snapshotId, {
        query: query.trim(),
        mode,
        top_k: topK,
        use_graph: useGraph,
      });
      setResults(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retrieval search failed.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
        <div>
          <CardTitle className="text-sm">Knowledge &amp; Hybrid RAG Explorer (pgvector + RRF + Graph)</CardTitle>
          <CardDescription>
            Retrieved chunks are candidate code evidence—not confirmed bug findings.
          </CardDescription>
        </div>
        <Button size="sm" onClick={handleIndex} disabled={indexing}>
          {indexing ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>Indexing...</span>
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" />
              <span>{status?.ready ? "Re-index Knowledge" : "Build Knowledge Index"}</span>
            </>
          )}
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        {error ? <Alert variant="error">{error}</Alert> : null}

        {status ? (
          <div className="grid grid-cols-2 gap-2 text-center text-xs sm:grid-cols-5">
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-foreground">{status.total_chunks}</p>
              <p className="text-[10px] text-muted">Chunks</p>
            </div>
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-accent">{status.embeddings_generated}</p>
              <p className="text-[10px] text-muted">Generated</p>
            </div>
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-verified">{status.embeddings_reused}</p>
              <p className="text-[10px] text-muted">Reused</p>
            </div>
            <div className="rounded border border-border bg-surface p-2">
              <p className="text-base font-semibold text-critical">{status.failed_chunks}</p>
              <p className="text-[10px] text-muted">Failed</p>
            </div>
            <div className="rounded border border-border bg-surface p-2">
              <p className="truncate font-mono text-[11px] font-medium text-foreground">{status.active_model}</p>
              <p className="text-[10px] text-muted">{status.embedding_dimension}-dim ({status.active_provider})</p>
            </div>
          </div>
        ) : null}

        <form onSubmit={handleSearch} className="space-y-2 rounded-md border border-border bg-surface p-3">
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted" />
              <Input
                aria-label="RAG retrieval query"
                placeholder="Query code by intent or exact symbol (e.g. findStudent or order auth)..."
                className="h-9 pl-8 text-xs"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            <select
              aria-label="Retrieval mode"
              value={mode}
              onChange={(e) => setMode(e.target.value as "semantic" | "keyword" | "hybrid")}
              className="h-9 rounded-md border border-border bg-card px-2.5 text-xs text-foreground"
            >
              <option value="hybrid">Mode: Hybrid (RRF)</option>
              <option value="semantic">Mode: Semantic (pgvector)</option>
              <option value="keyword">Mode: Keyword (FTS)</option>
            </select>
            <select
              aria-label="Top K results"
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="h-9 rounded-md border border-border bg-card px-2.5 text-xs text-foreground"
            >
              <option value={3}>Top 3</option>
              <option value={5}>Top 5</option>
              <option value={8}>Top 8</option>
            </select>
            <Button type="submit" size="sm" disabled={searching || !status?.ready}>
              {searching ? "Searching..." : "Retrieve"}
            </Button>
          </div>
          <label className="flex cursor-pointer items-center gap-2 text-[11px] text-muted">
            <input
              type="checkbox"
              checked={useGraph}
              onChange={(e) => setUseGraph(e.target.checked)}
              className="rounded border-border accent-accent"
            />
            Expand with bounded NetworkX dependency graph traversal
          </label>
        </form>

        {results ? (
          results.insufficient_context ? (
            <Alert variant="info">
              Insufficient context: no matching chunks were retrieved for this query.
            </Alert>
          ) : (
            <div className="space-y-2">
              <p className="text-[11px] text-muted">
                Retrieved <strong>{results.items.length}</strong> chunk(s) · {results.tokens_used}/{results.token_budget} tokens used
                {results.truncated ? " (budget truncated)" : ""}
              </p>
              {results.items.map((item) => (
                <div key={item.chunk_id} className="space-y-1.5 rounded-md border border-border bg-card p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="font-mono font-medium text-foreground">
                      {item.relative_path}:{item.start_line}–{item.end_line}
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant={item.retrieval_method === "graph_expanded" ? "warning" : "accent"}>
                        {item.retrieval_method}
                      </Badge>
                      <span className="font-mono text-muted">score {item.score}</span>
                    </div>
                  </div>
                  <p className="text-[10px] text-muted">{item.reasons.join(" · ")}</p>
                  <pre className="max-h-40 overflow-auto rounded border border-border bg-surface p-2 font-mono text-[11px] text-foreground">
                    {item.content}
                  </pre>
                </div>
              ))}
            </div>
          )
        ) : null}
      </CardContent>
    </Card>
  );
}
