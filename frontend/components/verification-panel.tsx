"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ShieldCheck } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  verificationService,
  type SandboxCapabilitiesDTO,
  type VerificationJobDTO,
} from "@/services/verification-service";

function verdictVariant(v: string): "success" | "warning" | "error" | "neutral" {
  if (v === "verified_for_tested_scenarios") return "success";
  if (v === "regression_detected" || v === "fix_failed" || v === "security_policy_blocked") return "error";
  if (v === "execution_unavailable" || v === "unsupported_project") return "warning";
  return "neutral";
}

export function VerificationPanel({ patchId }: { patchId: string }) {
  const [caps, setCaps] = useState<SandboxCapabilitiesDTO | null>(null);
  const [latest, setLatest] = useState<VerificationJobDTO | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reqSeqRef = useRef(0);

  const load = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    try {
      const [c, list] = await Promise.all([
        verificationService.capabilities().catch(() => null),
        verificationService.listForPatch(patchId),
      ]);
      if (seq !== reqSeqRef.current) return;
      setCaps(c);
      setLatest(list[0] ?? null);
    } catch (e) {
      if (seq !== reqSeqRef.current) return;
      setError(e instanceof Error ? e.message : "Failed to load verification status.");
    }
  }, [patchId]);

  useEffect(() => {
    setLatest(null);
    setError(null);
    setBusy(false);
    void load();
  }, [patchId, load]);

  useEffect(() => {
    if (!latest || !["queued", "running"].includes(latest.status)) return;
    let cancelled = false;
    timerRef.current = setTimeout(async () => {
      try {
        const updated = await verificationService.get(latest.id);
        if (!cancelled) setLatest(updated);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Polling failed.");
      }
    }, 1000);
    return () => {
      cancelled = true;
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [latest]);

  async function handleVerify() {
    const seq = ++reqSeqRef.current;
    setBusy(true);
    setError(null);
    try {
      const j = await verificationService.start(patchId, "untrusted_repository");
      if (seq !== reqSeqRef.current) return;
      setLatest(j);
    } catch (e) {
      if (seq !== reqSeqRef.current) return;
      setError(e instanceof Error ? e.message : "Failed to start verification.");
    } finally {
      if (seq === reqSeqRef.current) setBusy(false);
    }
  }

  const running = Boolean(latest && ["queued", "running"].includes(latest.status));
  const untrustedReady = Boolean(caps?.modes?.untrusted_repository?.available);

  return (
    <div className="space-y-2 border-t border-border pt-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold text-foreground">
          <ShieldCheck className="h-3.5 w-3.5 text-accent" />
          <span>Sandbox Fix Verification</span>
          <Badge variant={untrustedReady ? "success" : "warning"}>
            {untrustedReady ? "Isolated runner ready" : "Untrusted sandbox unavailable"}
          </Badge>
        </div>
        <Button size="sm" variant="outline" disabled={busy || running} onClick={handleVerify}>
          {running ? "Verifying..." : "Verify Fix"}
        </Button>
      </div>

      {error ? <Alert variant="error">{error}</Alert> : null}

      {latest ? (
        <div className="rounded border border-border bg-surface p-2 text-[11px]">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge variant={verdictVariant(latest.verdict)}>{latest.verdict}</Badge>
            <span className="text-muted">({latest.status} · {latest.execution_mode})</span>
          </div>
          {latest.verdict_reason ? <p className="mt-1 text-foreground">{latest.verdict_reason}</p> : null}
        </div>
      ) : null}
    </div>
  );
}
