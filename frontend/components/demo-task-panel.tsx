"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Play } from "lucide-react";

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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { taskService } from "@/services/task-service";
import type { TaskState, TaskStatusResponse } from "@/types/api";

const STATUS_BADGE: Record<
  TaskState,
  { label: string; variant: "neutral" | "info" | "success" | "error" }
> = {
  queued: { label: "Queued", variant: "neutral" },
  running: { label: "Running", variant: "info" },
  completed: { label: "Completed", variant: "success" },
  failed: { label: "Failed", variant: "error" },
};

const MAX_POLL_ATTEMPTS = 30;
const POLL_INTERVAL_MS = 1000;

export function DemoTaskPanel() {
  const [message, setMessage] = useState("Verify FastAPI -> Redis -> Celery");
  const [simulateFailure, setSimulateFailure] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [task, setTask] = useState<TaskStatusResponse | null>(null);

  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);
  const generationRef = useRef(0);

  function stopPolling() {
    generationRef.current += 1;
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      stopPolling();
    };
  }, []);

  function scheduleNextPoll(taskId: string, gen: number, attempt: number) {
    pollTimerRef.current = setTimeout(() => {
      void pollTaskStatus(taskId, gen, attempt);
    }, POLL_INTERVAL_MS);
  }

  async function pollTaskStatus(taskId: string, gen: number, attempt: number) {
    if (!mountedRef.current || gen !== generationRef.current) return;

    try {
      const latest = await taskService.getStatus(taskId);
      if (!mountedRef.current || gen !== generationRef.current) return;

      setTask(latest);
      if (latest.status === "completed" || latest.status === "failed") {
        stopPolling();
        return;
      }
      if (attempt >= MAX_POLL_ATTEMPTS) {
        stopPolling();
        setError(
          "Polling timed out before the task finished. Ensure the Celery worker is running."
        );
        return;
      }
      scheduleNextPoll(taskId, gen, attempt + 1);
    } catch (err) {
      if (!mountedRef.current || gen !== generationRef.current) return;
      stopPolling();
      setError(
        err instanceof Error ? err.message : "Failed to fetch task status."
      );
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    stopPolling();
    const currentGen = generationRef.current;
    setError(null);
    setSubmitting(true);
    try {
      const submitted = await taskService.submitDemo({
        message: message.trim() || "Hello AccessGuard",
        simulate_failure: simulateFailure,
      });
      if (!mountedRef.current || currentGen !== generationRef.current) return;
      setTask({ task_id: submitted.task_id, status: submitted.status });
      // Poll sequentially against the real backend/Redis/Celery task status until terminal state.
      scheduleNextPoll(submitted.task_id, currentGen, 1);
    } catch (err) {
      if (!mountedRef.current || currentGen !== generationRef.current) return;
      setError(
        err instanceof Error
          ? err.message
          : "Unable to submit background task."
      );
    } finally {
      if (mountedRef.current) setSubmitting(false);
    }
  }

  const badge = task ? STATUS_BADGE[task.status] : null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Background Task Verification (Demo)</CardTitle>
        <CardDescription>
          Submits a real Celery job through Redis and polls GET /api/v1/tasks/&#123;task_id&#125;
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="space-y-1">
            <Label htmlFor="task-message">Payload message</Label>
            <Input
              id="task-message"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              maxLength={200}
              disabled={submitting}
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="flex cursor-pointer items-center gap-2 text-xs text-muted">
              <input
                type="checkbox"
                checked={simulateFailure}
                onChange={(e) => setSimulateFailure(e.target.checked)}
                className="rounded border-border bg-background accent-accent"
              />
              Simulate worker failure
            </label>
            <Button type="submit" disabled={submitting}>
              <Play className="h-3.5 w-3.5" />
              <span>{submitting ? "Submitting..." : "Run Demo Task"}</span>
            </Button>
          </div>
        </form>

        {error ? <Alert variant="error">{error}</Alert> : null}

        {task && badge ? (
          <div className="space-y-2 rounded-md border border-border bg-background p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-xs text-muted">
                {task.task_id}
              </span>
              <Badge variant={badge.variant}>{badge.label}</Badge>
            </div>
            {task.error ? (
              <p className="text-xs text-critical">{task.error}</p>
            ) : null}
            {task.result ? (
              <pre className="overflow-x-auto rounded border border-border bg-surface p-2 font-mono text-[11px] text-foreground">
                {JSON.stringify(task.result, null, 2)}
              </pre>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
