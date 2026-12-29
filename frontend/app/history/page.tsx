"use client";
import { AppShell } from "@/components/layout/app-shell";
import { ProjectWorkspace } from "@/components/project-workspace";
import { AuditDashboardPanel } from "@/components/audit-dashboard-panel";
import { PageHeader } from "@/components/ui/page-header";
export default function HistoryPage() { return <AppShell><div className="space-y-6"><PageHeader title="Scan History" description="Select a repository snapshot and an audit to review previous results and reports." /><ProjectWorkspace>{(projectId, snapshotId) => <AuditDashboardPanel key={snapshotId} projectId={projectId} snapshotId={snapshotId} />}</ProjectWorkspace></div></AppShell>; }
