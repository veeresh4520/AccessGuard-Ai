"use client";
import Link from "next/link";
import { AppShell } from "@/components/layout/app-shell";
import { ProjectWorkspace } from "@/components/project-workspace";
import { AuditDashboardPanel } from "@/components/audit-dashboard-panel";
import { SystemStatusPanel } from "@/components/system-status-panel";
import { PageHeader } from "@/components/ui/page-header";
export default function DashboardPage() { return <AppShell><div className="space-y-6"><PageHeader title="Overview" description="Review current project findings and system status." actions={<Link className="text-sm text-accent underline" href="/projects">Manage projects</Link>} /><ProjectWorkspace>{(projectId, snapshotId) => <AuditDashboardPanel key={snapshotId} projectId={projectId} snapshotId={snapshotId} />}</ProjectWorkspace><SystemStatusPanel /></div></AppShell>; }
