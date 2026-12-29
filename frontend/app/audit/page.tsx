"use client";
import { AppShell } from "@/components/layout/app-shell";
import { ProjectWorkspace } from "@/components/project-workspace";
import { AuditPanel } from "@/components/audit-panel";
import { AuditDashboardPanel } from "@/components/audit-dashboard-panel";
import { PageHeader } from "@/components/ui/page-header";
export default function AuditPage() { return <AppShell><div className="space-y-6"><PageHeader title="Live Audit" description="Run an audit and review findings for the selected repository snapshot." /><ProjectWorkspace>{(projectId, snapshotId) => <div className="space-y-4" key={snapshotId}><AuditPanel projectId={projectId} snapshotId={snapshotId} /><AuditDashboardPanel projectId={projectId} snapshotId={snapshotId} /></div>}</ProjectWorkspace></div></AppShell>; }
