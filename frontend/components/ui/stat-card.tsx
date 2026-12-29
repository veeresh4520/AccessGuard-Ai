import type { LucideIcon } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  badge,
}: {
  label: string;
  value: string | number;
  hint?: string;
  icon: LucideIcon;
  badge?: React.ReactNode;
}) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-muted">{label}</span>
          <Icon className="h-4 w-4 text-muted" aria-hidden="true" />
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-semibold tracking-tight text-foreground">
            {value}
          </span>
          {badge}
        </div>
        {hint ? <p className="mt-1 text-[11px] text-muted">{hint}</p> : null}
      </CardContent>
    </Card>
  );
}
