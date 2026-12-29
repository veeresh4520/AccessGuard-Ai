export type Severity = "Critical" | "High" | "Medium" | "Low" | "Informational";

export type IssueCategory =
  | "Logical error"
  | "Runtime bug"
  | "Security vulnerability"
  | "Authentication"
  | "Authorization"
  | "Edge case"
  | "Performance"
  | "Database"
  | "Architecture"
  | "Code quality"
  | "Accessibility";

export type AgentName =
  | "Supervisor Agent"
  | "Bug Detection Agent"
  | "Security Agent"
  | "Edge Case Agent"
  | "Performance Agent"
  | "Critic Agent";

export type VerificationStatus =
  | "Verified"
  | "Unverified"
  | "Suspected"
  | "Build passed"
  | "Failed"
  | "Regression detected";

export type AgentRunState =
  | "Waiting"
  | "Queued"
  | "Running"
  | "Completed"
  | "Failed"
  | "Cancelled";

export interface SampleAgentInfo {
  id: string;
  name: AgentName;
  role: string;
  responsibilities: string[];
  status: AgentRunState;
  currentTask: string;
  elapsedSeconds: number;
  findingsCount: number;
  logs: string[];
}

export interface SampleIssue {
  id: string;
  title: string;
  category: IssueCategory;
  agent: AgentName;
  severity: Severity;
  confidence: number;
  snapshotId: string;
  filePath: string;
  language: string;
  startLine: number;
  endLine: number;
  originalCode: string;
  suggestedCode: string;
  evidence: string;
  rootCause: string;
  whyItBreaks: string;
  triggerConditions: string;
  failureScenario: string;
  impact: string;
  fixExplanation: string;
  potentialSideEffects: string;
  affectedFiles: string[];
  recommendedTests: string[];
  verificationStatus: VerificationStatus;
}

export interface ArchNodeData {
  label: string;
  category: "file" | "class" | "function" | "endpoint" | "database" | "module";
  path: string;
  language: string;
  description: string;
  inferred: boolean;
}

export interface FailureScenario {
  id: string;
  title: string;
  category: string;
  severity: Severity;
  preconditions: string;
  trigger: string;
  expectedBehavior: string;
  potentialFailure: string;
  impact: string;
  mitigation: string;
}

export interface UiUxFinding {
  id: string;
  title: string;
  category: "Contrast" | "Accessibility" | "Responsive" | "Keyboard" | "Labels" | "UI";
  severity: Severity;
  viewport: "Desktop" | "Mobile" | "Both";
  component: string;
  description: string;
  suggestion: string;
}

export interface SampleScanRecord {
  id: string;
  date: string;
  duration: string;
  status: "Completed" | "Partial" | "Failed";
  totalIssues: number;
  criticalCount: number;
  highCount: number;
  resolvedIssues: number;
  commitHash: string;
}
