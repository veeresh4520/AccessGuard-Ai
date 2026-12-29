import {
  AlertCircle,
  AlertTriangle,
  Info,
  ShieldAlert,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { Severity } from "@/types/audit";

const CONFIG: Record<
  Severity,
  { variant: "error" | "warning" | "info" | "neutral"; icon: typeof AlertCircle; className?: string }
> = {
  Critical: { variant: "error", icon: ShieldAlert },
  High: {
    variant: "warning",
    icon: AlertTriangle,
    className: "border-high/40 bg-high/10 text-high",
  },
  Medium: { variant: "warning", icon: AlertCircle },
  Low: { variant: "info", icon: Info },
  Informational: { variant: "neutral", icon: Info },
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  const { variant, icon: Icon, className } = CONFIG[severity];
  return (
    <Badge variant={variant} className={className}>
      <Icon className="h-3 w-3" aria-hidden="true" />
      <span>{severity}</span>
    </Badge>
  );
}
