"use client";

import { AppShell } from "@/components/layout/app-shell";
import { ResilienceLabPanel } from "@/components/simulation/ResilienceLabPanel";
import { PageHeader } from "@/components/ui/page-header";

export default function FailureSimulationsPage() {
  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Resilience Lab & Failure Simulations"
          description="Controlled chaos engineering, dependency discovery, safety policies, and deterministic invariant verification."
        />
        <ResilienceLabPanel />
      </div>
    </AppShell>
  );
}
