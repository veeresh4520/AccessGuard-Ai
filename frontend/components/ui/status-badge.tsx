import {
  CheckCircle2,
  Clock,
  HelpCircle,
  Loader2,
  XCircle,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { AgentRunState, VerificationStatus } from "@/types/audit";

export function VerificationBadge({ status }: { status: VerificationStatus }) {
  if (status === "Verified" || status === "Build passed") {
    return (
      <Badge variant="success">
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        <span>{status}</span>
      </Badge>
    );
  }
  if (status === "Failed" || status === "Regression detected") {
    return (
      <Badge variant="error">
        <XCircle className="h-3 w-3" aria-hidden="true" />
        <span>{status}</span>
      </Badge>
    );
  }
  return (
    <Badge variant="neutral">
      <HelpCircle className="h-3 w-3" aria-hidden="true" />
      <span>{status}</span>
    </Badge>
  );
}

export function AgentStatusBadge({ status }: { status: AgentRunState }) {
  if (status === "Completed") {
    return (
      <Badge variant="success">
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        <span>Completed</span>
      </Badge>
    );
  }
  if (status === "Running") {
    return (
      <Badge variant="info">
        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
        <span>Running</span>
      </Badge>
    );
  }
  if (status === "Failed" || status === "Cancelled") {
    return (
      <Badge variant="error">
        <XCircle className="h-3 w-3" aria-hidden="true" />
        <span>{status}</span>
      </Badge>
    );
  }
  return (
    <Badge variant="neutral">
      <Clock className="h-3 w-3" aria-hidden="true" />
      <span>{status}</span>
    </Badge>
  );
}
