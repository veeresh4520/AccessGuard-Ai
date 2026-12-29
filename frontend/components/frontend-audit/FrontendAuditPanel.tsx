"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, EyeOff, Globe, ShieldAlert, ShieldCheck } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  fetchFrontendAuditCapabilities,
  type BrowserCapabilities,
} from "@/services/frontend-audit";

export function FrontendAuditPanel() {
  const [capabilities, setCapabilities] = useState<BrowserCapabilities | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchFrontendAuditCapabilities()
      .then((data) => {
        if (active) setCapabilities(data);
      })
      .catch(() => {
        if (active) {
          setError("Backend frontend-audit capabilities unavailable. Sign in or start FastAPI to view live status.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-3">
        <Card className="border-border bg-card">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm text-foreground">
              <ShieldCheck className="h-4 w-4 text-accent" />
              Trusted Fixture Audit
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs text-muted">
            <Badge variant={capabilities?.trusted_fixture_enabled ? "success" : "neutral"}>
              {capabilities?.trusted_fixture_enabled ? "Enabled (Static DOM + WCAG)" : "Offline / Login Required"}
            </Badge>
            <p>
              Deterministic HTML/DOM accessibility, responsive overflow, and broken-link scanning for approved fixtures.
            </p>
          </CardContent>
        </Card>

        <Card className="border-border bg-card">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm text-foreground">
              <ShieldAlert className="h-4 w-4 text-high" />
              Untrusted Execution &amp; Visual AI
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs text-muted">
            <div className="flex flex-wrap gap-1.5">
              <Badge variant="error">Untrusted: Fail-Closed</Badge>
              <Badge variant={capabilities?.visual_ai_available ? "success" : "warning"}>
                <EyeOff className="mr-1 h-3 w-3" />
                {capabilities?.visual_ai_available ? "Visual AI Ready" : "Visual AI Unavailable"}
              </Badge>
            </div>
            <p>
              {capabilities?.visual_ai_reason ??
                "Screenshot multimodal analysis is off until explicitly authorized on a vision-capable model."}
            </p>
          </CardContent>
        </Card>

        <Card className="border-border bg-card">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm text-foreground">
              <Globe className="h-4 w-4 text-accent" />
              Browser Capabilities
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs text-muted">
            <div className="flex items-center justify-between">
              <span>Python Playwright</span>
              <Badge variant={capabilities?.python_playwright_available ? "success" : "neutral"}>
                {capabilities?.python_playwright_available ? "Installed" : "Not Installed"}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Node Playwright / Chromium</span>
              <Badge variant={capabilities?.node_playwright_available ? "success" : "neutral"}>
                {capabilities?.node_playwright_available ? "Available" : "Not Checked"}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Bundled axe-core</span>
              <Badge variant={capabilities?.axe_core_available ? "success" : "neutral"}>
                {capabilities?.axe_core_available ? "Available" : "Static Rules Active"}
              </Badge>
            </div>
          </CardContent>
        </Card>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-md border border-border bg-surface px-4 py-3 text-xs text-muted">
          <AlertTriangle className="h-4 w-4 shrink-0 text-medium" />
          <span>{error}</span>
        </div>
      )}

      {capabilities?.blocked_targets_summary?.length ? (
        <Card className="border-border bg-surface/60">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-foreground">
              Enforced Browser Security Policy (v{capabilities.policy_version})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="grid gap-1.5 text-xs text-muted md:grid-cols-2">
              {capabilities.blocked_targets_summary.map((item) => (
                <li key={item} className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-accent" />
                  <span>Blocked: {item}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      <p className="text-sm text-muted">Project-specific browser auditing is unavailable until an isolated execution environment is configured.</p>
    </div>
  );
}
