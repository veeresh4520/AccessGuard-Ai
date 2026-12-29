"use client";
import { AppShell } from "@/components/layout/app-shell";
import { ProjectWorkspace } from "@/components/project-workspace";
import { AuditDashboardPanel } from "@/components/audit-dashboard-panel";
import { PageHeader } from "@/components/ui/page-header";
export default function FixesPage() { return <AppShell><div className="space-y-6"><PageHeader title="Suggested Fixes" description="Select an audit finding to generate and review its proposed fix." /><ProjectWorkspace>{(projectId, snapshotId) => <AuditDashboardPanel key={snapshotId} projectId={projectId} snapshotId={snapshotId} />}</ProjectWorkspace></div></AppShell>; }
