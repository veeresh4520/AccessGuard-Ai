"use client";
import { AppShell } from "@/components/layout/app-shell";
import { ProjectWorkspace } from "@/components/project-workspace";
import { AuditDashboardPanel } from "@/components/audit-dashboard-panel";
import { PageHeader } from "@/components/ui/page-header";
export default function IssuesPage() { return <AppShell><div className="space-y-6"><PageHeader title="Issue Explorer" description="Search and review findings from your repository audits." /><ProjectWorkspace>{(projectId, snapshotId) => <AuditDashboardPanel key={snapshotId} projectId={projectId} snapshotId={snapshotId} />}</ProjectWorkspace></div></AppShell>; }
