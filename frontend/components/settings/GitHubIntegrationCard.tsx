"use client";

import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchGitHubStatus, type GitHubStatusDTO } from "@/services/github-service";

export function GitHubIntegrationCard() {
  const [status, setStatus] = useState<GitHubStatusDTO | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    fetchGitHubStatus()
      .then((data) => {
        if (active) {
          setStatus(data);
          setError(false);
        }
      })
      .catch(() => {
        if (active) {
          setStatus(null);
          setError(true);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <Card className="border-border bg-card">
      <CardHeader className="flex-row items-center justify-between">
        <div>
          <CardTitle className="text-sm text-foreground">GitHub App Integration</CardTitle>
          <CardDescription>Live status from GET /api/v1/github/status</CardDescription>
        </div>
        <Badge variant={error ? "error" : status?.integration_enabled ? "success" : "neutral"}>
          {error ? "Status Unavailable" : status?.integration_enabled ? "Enabled" : "Disabled (Safe Default)"}
        </Badge>
      </CardHeader>
      <CardContent className="space-y-2 text-xs text-muted">
        <div className="flex flex-wrap gap-1.5">
          <Badge variant={status?.app_configured ? "success" : "warning"}>
            App Credentials: {status?.app_configured ? "Configured" : "Not Set"}
          </Badge>
          <Badge variant={status?.webhook_secret_configured ? "success" : "warning"}>
            Webhook Secret: {status?.webhook_secret_configured ? "Configured" : "Not Set"}
          </Badge>
          <Badge variant={status?.fix_pr_enabled ? "success" : "neutral"}>
            Fix PRs: {status?.fix_pr_enabled ? "Enabled" : "Disabled"}
          </Badge>
        </div>
        {status?.missing_configuration?.length ? (
          <p>
            Missing env vars:{" "}
            <span className="font-mono text-[11px] text-foreground">
              {status.missing_configuration.join(", ")}
            </span>
          </p>
        ) : (
          <p>Webhook endpoint: <span className="font-mono text-[11px]">POST /api/v1/webhooks/github</span></p>
        )}
      </CardContent>
    </Card>
  );
}
