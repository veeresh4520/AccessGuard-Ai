"use client";

import { GitHubIntegrationCard } from "@/components/settings/GitHubIntegrationCard";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { useAuth } from "@/hooks/use-auth";

export default function SettingsPage() {
  const { user } = useAuth();

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Settings"
          description="Live account profile plus roadmap configuration sections. No API keys are stored in localStorage."
        />

        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle className="text-sm">Account &amp; Profile</CardTitle>
              <CardDescription>Live data from GET /api/v1/auth/me</CardDescription>
            </div>
            <Badge variant="success">Live</Badge>
          </CardHeader>
          <CardContent className="grid gap-4 text-xs sm:grid-cols-2">
            <div>
              <span className="text-muted">Username</span>
              <p className="mt-1 font-medium text-foreground">{user?.username}</p>
            </div>
            <div>
              <span className="text-muted">Email</span>
              <p className="mt-1 font-medium text-foreground">{user?.email}</p>
            </div>
            <div>
              <span className="text-muted">Account ID</span>
              <p className="mt-1 break-all font-mono text-foreground">{user?.id}</p>
            </div>
            <div>
              <span className="text-muted">Session Storage</span>
              <p className="mt-1 text-foreground">HttpOnly JWT cookie (no localStorage)</p>
            </div>
          </CardContent>
        </Card>

        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle className="text-sm">Appearance</CardTitle>
              <Badge variant="neutral">Cream &amp; Green</Badge>
            </CardHeader>
            <CardContent className="text-xs text-muted">
              Uses the AccessGuard AI warm cream developer theme (#FCFCF6 / #FFFFFF / #001E2B / #00684A) with Anton, Plus Jakarta Sans, and JetBrains Mono.
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle className="text-sm">AI Provider Config</CardTitle>
              <Badge variant="accent">Configuration</Badge>
            </CardHeader>
            <CardContent className="text-xs text-muted">
              LLM and embedding providers are configured strictly via backend environment variables—never stored in browser localStorage.
            </CardContent>
          </Card>

          <GitHubIntegrationCard />

          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle className="text-sm">Data Management</CardTitle>
              <Badge variant="neutral">Planned</Badge>
            </CardHeader>
            <CardContent className="text-xs text-muted">
              Snapshot retention, export controls, and account deletion endpoints will be wired in later phases.
            </CardContent>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
