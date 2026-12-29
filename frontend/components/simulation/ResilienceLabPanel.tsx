"use client";

import { useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck, Activity, AlertTriangle, CheckCircle2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  fetchSimulationCapabilities,
  type SimulationCapabilities,
} from "@/services/simulations";

export function ResilienceLabPanel() {
  const [capabilities, setCapabilities] = useState<SimulationCapabilities | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchSimulationCapabilities()
      .then((data) => {
        if (active) setCapabilities(data);
      })
      .catch(() => {
        if (active) {
          setError("Backend simulation capabilities unavailable. Sign in or check the backend.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const scenarios = capabilities?.supported_scenarios ?? [];

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-3">
        <Card className="border-border bg-card">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm text-foreground">
              <ShieldCheck className="h-4 w-4 text-accent" />
              Trusted Fixture Mode
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-xs text-muted">
            <Badge variant={capabilities?.trusted_fixture_enabled ? "success" : "neutral"}>
              {capabilities?.trusted_fixture_enabled ? "Enabled (Isolated)" : "Offline / Login Required"}
            </Badge>
            <p className="pt-1">
              Runs approved synthetic fixtures with bounded concurrency, deadlines, and guaranteed cleanup.
            </p>
          </CardContent>
        </Card>

        <Card className="border-border bg-card">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm text-foreground">
              <ShieldAlert className="h-4 w-4 text-high" />
              Untrusted Repository Mode
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-xs text-muted">
            <Badge variant="error">Disabled (Fail-Closed)</Badge>
            <p className="pt-1">
              {capabilities?.untrusted_reason ??
                "Requires gVisor (runsc) or microVM isolation before arbitrary user repositories can be executed."}
            </p>
          </CardContent>
        </Card>

        <Card className="border-border bg-card">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm text-foreground">
              <Activity className="h-4 w-4 text-accent" />
              Fault Injector Integrations
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs text-muted">
            <div className="flex items-center justify-between">
              <span>Toxiproxy</span>
              <Badge variant={capabilities?.toxiproxy_available ? "success" : "neutral"}>
                {capabilities?.toxiproxy_available ? "Available" : "Not Installed"}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>WireMock</span>
              <Badge variant={capabilities?.wiremock_available ? "success" : "neutral"}>
                {capabilities?.wiremock_available ? "Available" : "Not Installed"}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span>Docker CLI</span>
              <Badge variant={capabilities?.docker_available ? "success" : "neutral"}>
                {capabilities?.docker_available ? "Available" : "Not Checked"}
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
              Enforced Safety Policy (v{capabilities.policy_version})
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

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-foreground">
            Registered Simulation Scenarios ({scenarios.length})
          </h2>
          <Badge variant="neutral">Predicted vs. Executed Clearly Separated</Badge>
        </div>

        {scenarios.length > 0 ? (
          <div className="grid gap-4 md:grid-cols-2">
            {scenarios.map((sc) => (
              <Card key={sc.scenario_type} className="border-border bg-card">
                <CardHeader className="flex-row items-start justify-between gap-2 pb-2">
                  <div>
                    <CardTitle className="text-sm text-foreground">{sc.title}</CardTitle>
                    <p className="mt-0.5 font-mono text-[10px] text-muted">{sc.scenario_type}</p>
                  </div>
                  <Badge variant="success">{sc.execution_strategy}</Badge>
                </CardHeader>
                <CardContent className="space-y-2 text-xs leading-relaxed text-muted">
                  <p>{sc.description}</p>
                  <div className="flex flex-wrap gap-1">
                    {sc.required_dependencies.map((dep) => (
                      <Badge key={dep} variant="neutral">
                        {dep}
                      </Badge>
                    ))}
                  </div>
                  <p>
                    <strong className="text-foreground">Cleanup:</strong> {sc.cleanup_strategy}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted">No scenarios available. Project execution requires a supported isolated runtime.</p>
        )}
      </section>
    </div>
  );
}
