"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { systemService } from "@/services/system-service";
import type { ComponentStatus, SystemStatusResponse } from "@/types/api";

const COMPONENT_LABELS: Record<string, string> = {
  api: "FastAPI Backend",
  database: "PostgreSQL",
  redis: "Redis",
  celery_worker: "Celery Worker",
};

function statusVariant(status: ComponentStatus["status"]) {
  if (status === "up") return "success" as const;
  if (status === "degraded") return "warning" as const;
  return "error" as const;
}

export function SystemStatusPanel() {
  const [data, setData] = useState<SystemStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const status = await systemService.status();
      setData(status);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load system status."
      );
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  return (
    <Card id="system">
      <CardHeader className="flex-row items-center justify-between gap-2">
        <div>
          <CardTitle>System Connection Status</CardTitle>
          <CardDescription>
            Live, sanitized health reported by GET /api/v1/system/status
          </CardDescription>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void loadStatus()}
          disabled={loading}
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </Button>
      </CardHeader>
      <CardContent className="space-y-3">
        {loading && !data ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[1, 2, 3, 4].map((i) => (
              <div
                key={i}
                className="h-20 animate-pulse rounded-md border border-border bg-background"
              />
            ))}
          </div>
        ) : null}

        {error ? <Alert variant="error">{error}</Alert> : null}

        {data ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(data.components).map(([key, comp]) => (
              <div
                key={key}
                className="rounded-md border border-border bg-background p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-foreground">
                    {COMPONENT_LABELS[key] ?? key}
                  </span>
                  <Badge variant={statusVariant(comp.status)}>
                    {comp.status.toUpperCase()}
                  </Badge>
                </div>
                <p className="mt-2 text-[11px] text-muted">
                  {comp.detail ?? "No details"}
                </p>
                {typeof comp.latency_ms === "number" ? (
                  <p className="mt-1 font-mono text-[11px] text-muted">
                    {comp.latency_ms.toFixed(1)} ms
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
