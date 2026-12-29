import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
  {
    variants: {
      variant: {
        neutral: "border-border bg-surface text-muted",
        success: "border-verified/30 bg-surface-hover text-verified",
        warning: "border-medium/30 bg-amber-50 text-medium",
        error: "border-critical/30 bg-red-50 text-critical",
        info: "border-info/30 bg-blue-50 text-info",
        accent: "border-accent/30 bg-surface-hover text-accent",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant, className }))} {...props} />
  );
}
