"use client";

import { RepositoryChatPanel } from "@/components/chat/RepositoryChatPanel";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/ui/page-header";
import { ProjectWorkspace } from "@/components/project-workspace";

export default function RepoChatPage() {
  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Repository AI Chat"
          description="Snapshot-scoped conversational Q&A backed by hybrid RAG, architecture graph traversal, and validated citations."
        />
        <ProjectWorkspace>{(projectId, snapshotId) => <RepositoryChatPanel key={`${projectId}-${snapshotId}`} projectId={projectId} snapshotId={snapshotId} />}</ProjectWorkspace>
      </div>
    </AppShell>
  );
}
