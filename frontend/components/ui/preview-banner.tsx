import { FlaskConical } from "lucide-react";

export function PreviewBanner({
  phase,
  message,
}: {
  phase: string;
  message?: string;
}) {
  return (
    <div
      role="status"
      className="flex items-start gap-2.5 rounded-md border border-accent/25 bg-surface px-3.5 py-2.5 text-xs text-foreground"
    >
      <FlaskConical
        className="mt-0.5 h-4 w-4 shrink-0 text-accent"
        aria-hidden="true"
      />
      <p className="leading-relaxed text-muted">
        <span className="font-semibold text-accent">
          Sample Preview ({phase})
        </span>{" "}
        —{" "}
        {message ??
          "Displaying explicitly labeled fictional demonstration data. Real backend functionality will be connected in this phase."}
      </p>
    </div>
  );
}
