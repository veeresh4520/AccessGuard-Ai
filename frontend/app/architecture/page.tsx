"use client";
import { useState } from "react";
import { AppShell } from "@/components/layout/app-shell";
import { ProjectWorkspace } from "@/components/project-workspace";
import { PageHeader } from "@/components/ui/page-header";
import { Button } from "@/components/ui/button";
import { apiRequest } from "@/services/api-client";

type Summary = { id: string; node_count: number; edge_count: number; cycle_count: number; violation_count: number };
type Node = { node_id: string; display_name: string; node_type: string; source_path: string | null; layer: string };
type Edge = { source_id: string; target_id: string; relationship_type: string; confidence: string };
function Architecture({ snapshotId }: { snapshotId: string }) {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [nodes, setNodes] = useState<Node[]>([]);
  const [edges, setEdges] = useState<Edge[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function analyze() {
    setBusy(true); setError(null); setSummary(null); setNodes([]); setEdges([]);
    try {
      const result = await apiRequest<Summary>(`/api/v1/snapshots/${encodeURIComponent(snapshotId)}/architecture-analyses`, { method: "POST", body: "{}" });
      const graph = await apiRequest<{ nodes: Node[]; edges: Edge[] }>(`/api/v1/architecture/${encodeURIComponent(result.id)}/graph?limit=500`);
      setSummary(result); setNodes(graph.nodes); setEdges(graph.edges);
    } catch (e) { setError(e instanceof Error ? e.message : "Architecture analysis failed."); }
    finally { setBusy(false); }
  }
  return <section className="space-y-4 rounded border border-border bg-card p-4">
    <p className="text-sm text-muted">Run repository intelligence on the project page first; architecture uses its parsed symbols and relationships.</p>
    <Button onClick={analyze} disabled={busy}>{busy ? "Analyzing…" : "Analyze architecture"}</Button>
    {error && <p role="alert" className="text-critical">{error}</p>}
    {summary && <><p>{summary.node_count} nodes · {summary.edge_count} relationships · {summary.cycle_count} cycles · {summary.violation_count} violations</p><p className="text-xs text-muted">Showing up to 500 nodes and relationships between them.</p>
      {nodes.length === 0 ? <p>No architecture nodes found. Run repository intelligence first.</p> : <ul className="space-y-1">{nodes.map((n) => <li key={n.node_id} className="rounded border border-border p-2 text-sm"><strong>{n.display_name}</strong> · {n.node_type} · {n.layer} {n.source_path && <span className="font-mono text-xs">{n.source_path}</span>}</li>)}</ul>}
      {edges.length > 0 && <details><summary>Relationships ({edges.length})</summary><ul className="space-y-1 text-xs">{edges.map((e, i) => <li key={`${e.source_id}-${e.target_id}-${i}`}>{e.source_id} → {e.target_id} · {e.relationship_type} ({e.confidence})</li>)}</ul></details>}
    </>}
  </section>;
}
export default function ArchitecturePage() { return <AppShell><div className="space-y-6"><PageHeader title="Architecture" description="Analyze relationships in a repository snapshot." /><ProjectWorkspace>{(_projectId, snapshotId) => <Architecture key={snapshotId} snapshotId={snapshotId} />}</ProjectWorkspace></div></AppShell>; }
