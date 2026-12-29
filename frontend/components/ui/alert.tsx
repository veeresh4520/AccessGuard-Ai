import * as React from "react";

import { cn } from "@/lib/utils";

export function Alert({
  variant = "error",
  className,
  children,
}: {
  variant?: "error" | "success" | "info";
  className?: string;
  children: React.ReactNode;
}) {
  const styles = {
    error: "border-critical/30 bg-red-50 text-critical",
    success: "border-verified/30 bg-surface-hover text-verified",
    info: "border-info/30 bg-blue-50 text-info",
  };
  return (
    <div
      role="alert"
      className={cn(
        "rounded-md border px-3 py-2 text-xs leading-relaxed",
        styles[variant],
        className
      )}
    >
      {children}
    </div>
  );
}
