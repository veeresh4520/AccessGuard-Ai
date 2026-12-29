"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { createConversation, listConversations, listMessages, sendChatMessage, type ChatMessageDTO } from "@/services/chat-service";

export function RepositoryChatPanel({ projectId, snapshotId }: { projectId: string; snapshotId: string }) {
  const [conversationId, setConversationId] = useState("");
  const [messages, setMessages] = useState<ChatMessageDTO[]>([]);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    setConversationId(""); setMessages([]); setError(null); setDraft(""); setLoading(true);
    listConversations(projectId).then(async ({ conversations }) => {
      const existing = conversations.find((c) => c.snapshot_id === snapshotId);
      if (!active || !existing) return;
      const history = await listMessages(existing.id);
      if (active) { setConversationId(existing.id); setMessages(history.messages); }
    }).catch((e) => { if (active) setError(e instanceof Error ? e.message : "Could not load conversation."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [projectId, snapshotId]);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text || busy || loading) return;
    setBusy(true); setError(null);
    try {
      const id = conversationId || (await createConversation(projectId, snapshotId, "Repository conversation")).id;
      setConversationId(id);
      await sendChatMessage(id, text, true);
      const history = await listMessages(id);
      setMessages(history.messages); setDraft("");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not send message."); }
    finally { setBusy(false); }
  }
  return <section className="space-y-4 rounded border border-border bg-card p-4">
    <p className="text-sm text-muted">Answers use evidence from the selected snapshot. Index the repository in its project page for better results.</p>
    {loading && <p>Loading conversation…</p>}
    {!loading && messages.length === 0 && <p className="text-sm text-muted">Ask a question about this repository.</p>}
    {messages.map((m) => <article key={m.id} className="rounded border border-border bg-background p-3 text-sm">
      <strong>{m.role === "user" ? "You" : "Assistant"}</strong>
      {m.role === "assistant" && <span className="ml-2 text-xs text-muted">{m.generation_mode === "llm_grounded" ? "AI generated" : "Evidence summary (AI unavailable or disabled)"}</span>}
      <p className="mt-2 whitespace-pre-wrap">{m.content}</p>
      {m.citations?.map((c) => <p key={c.citation_id} className="mt-2 font-mono text-xs text-muted">{c.relative_path ?? c.evidence_type}{c.start_line ? `:${c.start_line}` : ""} — {c.excerpt}</p>)}
    </article>)}
    {error && <p role="alert" className="text-sm text-critical">{error}</p>}
    <form onSubmit={submit} className="flex gap-2"><Input aria-label="Ask a question about your repository" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Ask about your repository…" /><Button disabled={busy || loading || !draft.trim()}>{busy ? "Sending…" : "Send"}</Button></form>
  </section>;
}
