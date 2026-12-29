"use client";

import { FrontendAuditPanel } from "@/components/frontend-audit/FrontendAuditPanel";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/ui/page-header";

export default function UiUxAuditPage() {
  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="UI/UX & Accessibility Audit"
          description="Framework & route discovery, WCAG accessibility checks, responsive layout inspection, and browser safety policies."
        />
        <FrontendAuditPanel />
      </div>
    </AppShell>
  );
}
