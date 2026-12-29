import type {
  ArchNodeData,
  FailureScenario,
  SampleAgentInfo,
  SampleIssue,
  SampleScanRecord,
  UiUxFinding,
} from "@/types/audit";

/**
 * EXPLICITLY LABELED DEMONSTRATION FIXTURES (Phase 1 Preview Only).
 * These records are fictional sample data used to demonstrate UI workflows
 * before Phases 2–9 connect real ingestion, RAG, and multi-agent execution.
 * Never merge these silently into real backend API responses.
 */

export const SAMPLE_REPOSITORY = {
  id: "sample",
  name: "acme-commerce-api (Sample Preview)",
  description: "Fictional Java Spring Boot + TypeScript Next.js demo repository",
  branch: "main",
  snapshotId: "snap_sample_01",
  languages: [
    { name: "TypeScript", percent: 48, color: "#3B82F6" },
    { name: "Java", percent: 34, color: "#F97316" },
    { name: "JavaScript", percent: 12, color: "#EAB308" },
    { name: "SQL", percent: 6, color: "#00684A" },
  ],
  frameworks: ["Next.js", "Spring Boot", "Express.js"],
  fileTree: [
    "src/controllers/OrderController.java",
    "src/services/PaymentService.java",
    "src/repositories/OrderRepository.java",
    "src/auth/jwtMiddleware.ts",
    "src/app/api/orders/route.ts",
    "src/components/CheckoutForm.tsx",
    "src/lib/httpClient.ts",
  ],
};

export const SAMPLE_AGENTS: SampleAgentInfo[] = [
  {
    id: "supervisor",
    name: "Supervisor Agent",
    role: "Orchestration & Budget Control",
    responsibilities: [
      "Analyzes repository metadata",
      "Builds audit execution plan",
      "Assigns tasks & enforces token budgets",
    ],
    status: "Completed",
    currentTask: "Dispatched 4 specialist tasks (sample simulation)",
    elapsedSeconds: 4,
    findingsCount: 0,
    logs: [
      "[00:00] Loaded sample snapshot metadata (snap_sample_01)",
      "[00:02] Planned parallel specialist passes within budget",
      "[00:04] Waiting for Critic validation stage",
    ],
  },
  {
    id: "bug",
    name: "Bug Detection Agent",
    role: "Logic & Runtime Analysis",
    responsibilities: [
      "Detects incorrect conditions and off-by-one bugs",
      "Identifies null dereferences and runtime exceptions",
      "Checks cross-file business logic",
    ],
    status: "Completed",
    currentTask: "Finished checkout calculation review",
    elapsedSeconds: 18,
    findingsCount: 2,
    logs: [
      "[00:05] Analyzed src/services/PaymentService.java",
      "[00:14] Flagged floating-point rounding risk in discount logic",
      "[00:18] Emitted 2 structured candidate findings",
    ],
  },
  {
    id: "security",
    name: "Security Agent",
    role: "Auth, Authz & Input Safety",
    responsibilities: [
      "Checks ownership validation and JWT verification",
      "Inspects input validation & credential handling",
      "Correlates deterministic scanner evidence",
    ],
    status: "Running",
    currentTask: "Checking ownership guard on /api/orders/[id]",
    elapsedSeconds: 23,
    findingsCount: 3,
    logs: [
      "[00:05] Loaded simulated Semgrep & Gitleaks evidence",
      "[00:16] Flagged missing owner check in OrderController.java",
      "[00:23] Inspecting token middleware expiration handling",
    ],
  },
  {
    id: "edge",
    name: "Edge Case Agent",
    role: "Boundaries & Failure Modes",
    responsibilities: [
      "Checks empty/null inputs and boundary values",
      "Identifies duplicate request & race conditions",
      "Models database and network timeouts",
    ],
    status: "Queued",
    currentTask: "Awaiting concurrency batch slot",
    elapsedSeconds: 0,
    findingsCount: 2,
    logs: ["[00:04] Queued behind Supervisor dependency barrier"],
  },
  {
    id: "performance",
    name: "Performance Agent",
    role: "Algorithms & DB Efficiency",
    responsibilities: [
      "Detects N+1 queries and unindexed lookups",
      "Flags unnecessary loops and redundant API calls",
      "Checks resource and memory usage",
    ],
    status: "Waiting",
    currentTask: "Waiting for repository call graph",
    elapsedSeconds: 0,
    findingsCount: 1,
    logs: ["[00:04] Waiting for upstream task completion"],
  },
  {
    id: "critic",
    name: "Critic Agent",
    role: "Evidence Verification & Dedup",
    responsibilities: [
      "Verifies exact file paths and line numbers",
      "Checks if existing code mitigates reported issues",
      "Deduplicates and rejects unsupported claims",
    ],
    status: "Waiting",
    currentTask: "Pending specialist findings",
    elapsedSeconds: 0,
    findingsCount: 0,
    logs: ["[00:04] Will execute after specialist agents report"],
  },
];

export const SAMPLE_ISSUES: SampleIssue[] = [
  {
    id: "ISS-SAMPLE-001",
    title: "Missing resource ownership check on order lookup endpoint",
    category: "Authorization",
    agent: "Security Agent",
    severity: "Critical",
    confidence: 0.94,
    snapshotId: "snap_sample_01",
    filePath: "src/controllers/OrderController.java",
    language: "java",
    startLine: 4,
    endLine: 8,
    originalCode: `@GetMapping("/api/orders/{orderId}")
public ResponseEntity<OrderDto> getOrder(@PathVariable UUID orderId, Principal user) {
    Order order = orderRepository.findById(orderId)
        .orElseThrow(() -> new NotFoundException("Order not found"));
    return ResponseEntity.ok(OrderDto.from(order));
}`,
    suggestedCode: `@GetMapping("/api/orders/{orderId}")
public ResponseEntity<OrderDto> getOrder(@PathVariable UUID orderId, Principal user) {
    Order order = orderRepository.findById(orderId)
        .orElseThrow(() -> new NotFoundException("Order not found"));
    if (!order.getUserEmail().equalsIgnoreCase(user.getName())) {
        throw new ForbiddenException("Access denied");
    }
    return ResponseEntity.ok(OrderDto.from(order));
}`,
    evidence: "Sample static check: Principal parameter is accepted by getOrder() but never referenced before returning the Order DTO.",
    rootCause: "Authorization relies solely on authentication without verifying that the authenticated user owns the requested order record.",
    whyItBreaks: "Any authenticated user who knows or enumerates another customer's order UUID can read that order's details (IDOR).",
    triggerConditions: "User B sends GET /api/orders/{orderId_of_User_A} with a valid JWT.",
    failureScenario: "A customer discovers an order UUID from a shared link or log and retrieves shipping address and payment metadata belonging to another user.",
    impact: "Cross-user data exposure, privacy breach, and potential regulatory noncompliance.",
    fixExplanation: "Verify order ownership against the authenticated principal before serializing and returning the Order DTO.",
    potentialSideEffects: "Admin support endpoints must use a separate role-checked endpoint if cross-user lookup is legitimately required.",
    affectedFiles: ["src/repositories/OrderRepository.java", "src/services/PaymentService.java"],
    recommendedTests: [
      "Authenticated owner receives 200 OK with their order.",
      "Different authenticated user receives 403 Forbidden.",
      "Unauthenticated caller receives 401 Unauthorized.",
    ],
    verificationStatus: "Unverified",
  },
  {
    id: "ISS-SAMPLE-002",
    title: "Duplicate checkout requests can charge customer twice",
    category: "Edge case",
    agent: "Edge Case Agent",
    severity: "High",
    confidence: 0.88,
    snapshotId: "snap_sample_01",
    filePath: "src/app/api/orders/route.ts",
    language: "typescript",
    startLine: 1,
    endLine: 7,
    originalCode: `export async function POST(req: Request) {
  const body = await req.json();
  const charge = await paymentClient.charge(body.amount, body.cardToken);
  const order = await db.orders.create({ data: { amount: body.amount, chargeId: charge.id } });
  return Response.json(order, { status: 201 });
}`,
    suggestedCode: `export async function POST(req: Request) {
  const idempotencyKey = req.headers.get("Idempotency-Key");
  if (!idempotencyKey) {
    return Response.json({ error: "Idempotency-Key header is required" }, { status: 400 });
  }
  const existing = await db.orders.findUnique({ where: { idempotencyKey } });
  if (existing) {
    return Response.json(existing, { status: 200 });
  }
  const body = await req.json();
  const charge = await paymentClient.charge(body.amount, body.cardToken, { idempotencyKey });
  const order = await db.orders.create({
    data: { amount: body.amount, chargeId: charge.id, idempotencyKey },
  });
  return Response.json(order, { status: 201 });
}`,
    evidence: "Sample analysis: POST handler calls paymentClient.charge() without reading or persisting an idempotency key.",
    rootCause: "No idempotency token or unique database constraint prevents double processing when clients retry on slow networks.",
    whyItBreaks: "Double-clicking Submit or retrying after a timeout triggers two independent payment charges.",
    triggerConditions: "Two identical POST /api/orders requests arrive within a short window.",
    failureScenario: "User submits payment on mobile data; the response times out after charging, browser retries, and customer is billed twice.",
    impact: "Duplicate charges, refund overhead, chargeback fees, and loss of customer trust.",
    fixExplanation: "Require an Idempotency-Key header, enforce a unique index in DB, and forward the key to the payment gateway.",
    potentialSideEffects: "Frontend checkout form must generate a UUID key per checkout attempt and clear it only after completion.",
    affectedFiles: ["src/components/CheckoutForm.tsx", "src/services/PaymentService.java"],
    recommendedTests: [
      "Sending the same Idempotency-Key twice returns the original order and charges once.",
      "Missing Idempotency-Key returns 400 Bad Request.",
    ],
    verificationStatus: "Unverified",
  },
  {
    id: "ISS-SAMPLE-003",
    title: "Potential N+1 database query while loading order line items",
    category: "Performance",
    agent: "Performance Agent",
    severity: "Medium",
    confidence: 0.86,
    snapshotId: "snap_sample_01",
    filePath: "src/services/PaymentService.java",
    language: "java",
    startLine: 2,
    endLine: 6,
    originalCode: `public List<OrderSummary> getRecentSummaries() {
    List<Order> orders = orderRepository.findTop50ByOrderByCreatedAtDesc();
    return orders.stream()
        .map(order -> new OrderSummary(order.getId(), itemRepository.findByOrderId(order.getId())))
        .toList();
}`,
    suggestedCode: `public List<OrderSummary> getRecentSummaries() {
    List<Order> orders = orderRepository.findTop50WithItems();
    return orders.stream()
        .map(order -> new OrderSummary(order.getId(), order.getItems()))
        .toList();
}`,
    evidence: "Sample AST pattern: repository call itemRepository.findByOrderId() executed inside stream().map() loop.",
    rootCause: "Line items are fetched one order at a time inside a loop instead of eager/batch fetching.",
    whyItBreaks: "50 orders trigger 51 database round-trips (1 + 50), multiplying latency under concurrent traffic.",
    triggerConditions: "Dashboard loads recent orders for an active store.",
    failureScenario: "At peak traffic, connection pool saturates due to dozens of sequential item queries per request.",
    impact: "High p95 latency and elevated database CPU/connection usage.",
    fixExplanation: "Use a single JOIN FETCH or batched WHERE order_id IN (...) query.",
    potentialSideEffects: "Ensure pagination limit applies cleanly when joining one-to-many relations.",
    affectedFiles: ["src/repositories/OrderRepository.java"],
    recommendedTests: [
      "Assert SQL query count is <= 2 when fetching 50 orders.",
      "Verify summaries still match expected line item totals.",
    ],
    verificationStatus: "Unverified",
  },
  {
    id: "ISS-SAMPLE-004",
    title: "Missing request timeout on outbound payment HTTP client",
    category: "Runtime bug",
    agent: "Bug Detection Agent",
    severity: "High",
    confidence: 0.91,
    snapshotId: "snap_sample_01",
    filePath: "src/lib/httpClient.ts",
    language: "typescript",
    startLine: 1,
    endLine: 5,
    originalCode: `export async function postJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json() as Promise<T>;
}`,
    suggestedCode: `export async function postJson<T>(url: string, body: unknown, timeoutMs = 8000): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    if (!res.ok) {
      throw new Error(\`HTTP error \${res.status}\`);
    }
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}`,
    evidence: "Sample static check: fetch() called without AbortSignal timeout or res.ok status validation.",
    rootCause: "Default fetch() waits indefinitely on stalled upstream sockets and resolves non-2xx responses without throwing.",
    whyItBreaks: "An unresponsive upstream API hangs request workers and can fail silently when res.json() parses an HTML 502 error page.",
    triggerConditions: "Upstream payment provider stalls or returns HTTP 502.",
    failureScenario: "Node.js worker accumulates hung promises during a provider outage, exhausting memory and degrading all routes.",
    impact: "Cascading downtime and confusing JSON parse errors.",
    fixExplanation: "Attach an AbortController timeout and check res.ok before parsing JSON.",
    potentialSideEffects: "Callers must catch timeout/HTTP errors and present retry-safe messages.",
    affectedFiles: ["src/app/api/orders/route.ts"],
    recommendedTests: [
      "Mock a delayed response beyond timeoutMs and assert AbortError.",
      "Mock HTTP 502 and assert error is thrown.",
    ],
    verificationStatus: "Unverified",
  },
  {
    id: "ISS-SAMPLE-005",
    title: "JWT secret falls back to empty string when env var is missing",
    category: "Authentication",
    agent: "Security Agent",
    severity: "Critical",
    confidence: 0.96,
    snapshotId: "snap_sample_01",
    filePath: "src/auth/jwtMiddleware.ts",
    language: "typescript",
    startLine: 1,
    endLine: 4,
    originalCode: `const JWT_SECRET = process.env.JWT_SECRET ?? "";
export function verifySession(token: string) {
  return jwt.verify(token, JWT_SECRET);
}`,
    suggestedCode: `const JWT_SECRET = process.env.JWT_SECRET;
if (!JWT_SECRET || JWT_SECRET.length < 32) {
  throw new Error("JWT_SECRET environment variable must be set (min 32 chars).");
}
export function verifySession(token: string) {
  return jwt.verify(token, JWT_SECRET, { algorithms: ["HS256"] });
}`,
    evidence: "Sample check: nullish coalescing fallback ?? \"\" allows booting with an empty signing secret.",
    rootCause: "Missing startup environment validation and unpinned JWT verification algorithm.",
    whyItBreaks: "If JWT_SECRET is omitted in deployment, attackers can forge arbitrary session tokens signed with an empty string.",
    triggerConditions: "Container starts with JWT_SECRET unset or misspelled.",
    failureScenario: "A typo in production deployment config silently disables token integrity guarantees.",
    impact: "Complete authentication bypass and account takeover risk.",
    fixExplanation: "Fail fast at startup when JWT_SECRET is missing or short, and explicitly pin accepted algorithms.",
    potentialSideEffects: "Local dev setups must define JWT_SECRET in .env.",
    affectedFiles: ["src/controllers/OrderController.java"],
    recommendedTests: [
      "Verify module throws on startup when JWT_SECRET is missing.",
      "Verify forged token with wrong algorithm is rejected.",
    ],
    verificationStatus: "Unverified",
  },
  {
    id: "ISS-SAMPLE-006",
    title: "Missing explicit label association on checkout coupon input",
    category: "Accessibility",
    agent: "Edge Case Agent",
    severity: "Low",
    confidence: 0.82,
    snapshotId: "snap_sample_01",
    filePath: "src/components/CheckoutForm.tsx",
    language: "typescript",
    startLine: 1,
    endLine: 4,
    originalCode: `<div className="coupon">
  <span>Promo code</span>
  <input type="text" placeholder="Enter code" />
</div>`,
    suggestedCode: `<div className="coupon">
  <label htmlFor="promo-code">Promo code</label>
  <input id="promo-code" type="text" placeholder="Enter code" />
</div>`,
    evidence: "Sample check: <input> has no associated <label htmlFor> or aria-label.",
    rootCause: "Uses a decorative <span> instead of semantic <label>.",
    whyItBreaks: "Screen readers announce the field without its accessible name, and clicking the text does not focus the input.",
    triggerConditions: "Keyboard or screen-reader navigation of checkout form.",
    failureScenario: "Assistive technology users cannot tell which field expects the promo code.",
    impact: "Reduced WCAG 2.1 Level A accessibility compliance.",
    fixExplanation: "Use <label htmlFor=\"promo-code\"> paired with id=\"promo-code\".",
    potentialSideEffects: "None.",
    affectedFiles: [],
    recommendedTests: ["Query input by accessible label 'Promo code' in component test."],
    verificationStatus: "Unverified",
  },
];

export const SAMPLE_ARCH_NODES: Array<{
  id: string;
  position: { x: number; y: number };
  data: ArchNodeData;
}> = [
  {
    id: "checkout",
    position: { x: 40, y: 120 },
    data: {
      label: "CheckoutForm.tsx",
      category: "file",
      path: "src/components/CheckoutForm.tsx",
      language: "TypeScript",
      description: "Client checkout UI sending order creation requests.",
      inferred: false,
    },
  },
  {
    id: "orders-api",
    position: { x: 300, y: 120 },
    data: {
      label: "POST /api/orders",
      category: "endpoint",
      path: "src/app/api/orders/route.ts",
      language: "TypeScript",
      description: "Next.js API route handling order creation.",
      inferred: false,
    },
  },
  {
    id: "jwt-mw",
    position: { x: 300, y: 20 },
    data: {
      label: "verifySession()",
      category: "function",
      path: "src/auth/jwtMiddleware.ts",
      language: "TypeScript",
      description: "Validates JWT session tokens.",
      inferred: false,
    },
  },
  {
    id: "order-ctrl",
    position: { x: 560, y: 120 },
    data: {
      label: "OrderController",
      category: "class",
      path: "src/controllers/OrderController.java",
      language: "Java",
      description: "Spring Boot controller serving order details.",
      inferred: false,
    },
  },
  {
    id: "payment-svc",
    position: { x: 560, y: 240 },
    data: {
      label: "PaymentService",
      category: "class",
      path: "src/services/PaymentService.java",
      language: "Java",
      description: "Aggregates order summaries and payment calls.",
      inferred: true,
    },
  },
  {
    id: "order-repo",
    position: { x: 820, y: 180 },
    data: {
      label: "OrderRepository",
      category: "database",
      path: "src/repositories/OrderRepository.java",
      language: "Java / SQL",
      description: "PostgreSQL persistence layer for orders & items.",
      inferred: false,
    },
  },
];

export const SAMPLE_ARCH_EDGES = [
  { id: "e1", source: "checkout", target: "orders-api", label: "POST", animated: true },
  { id: "e2", source: "orders-api", target: "jwt-mw", label: "verifies" },
  { id: "e3", source: "orders-api", target: "order-ctrl", label: "proxies" },
  { id: "e4", source: "order-ctrl", target: "order-repo", label: "queries" },
  { id: "e5", source: "order-ctrl", target: "payment-svc", label: "calls (inferred)" },
  { id: "e6", source: "payment-svc", target: "order-repo", label: "N+1 loop" },
];

export const SAMPLE_FAILURE_SCENARIOS: FailureScenario[] = [
  {
    id: "SIM-01",
    title: "Database unavailable",
    category: "Infrastructure",
    severity: "Critical",
    preconditions: "PostgreSQL stops accepting TCP connections during peak traffic.",
    trigger: "Incoming requests hit GET /api/v1/ready and POST /api/v1/projects.",
    expectedBehavior: "Readiness returns 503; write endpoints fail cleanly without leaking SQL errors.",
    potentialFailure: "Connection pool stalls or raw stack traces leak DB hostnames.",
    impact: "Temporary write outage and degraded monitoring accuracy.",
    mitigation: "Strict connect_timeout, centralized exception envelope, and 503 readiness probes.",
  },
  {
    id: "SIM-02",
    title: "Duplicate requests",
    category: "Concurrency",
    severity: "High",
    preconditions: "User submits a mutation form twice over a slow mobile network.",
    trigger: "Two identical POST requests arrive within 200ms.",
    expectedBehavior: "Only one record/charge is created; second request returns original result.",
    potentialFailure: "Duplicate DB rows or double payment charges.",
    impact: "Financial loss and inconsistent state.",
    mitigation: "Require Idempotency-Key header and unique DB constraints.",
  },
  {
    id: "SIM-03",
    title: "Expired authentication",
    category: "Security",
    severity: "Medium",
    preconditions: "User session JWT passes its expiration timestamp (exp).",
    trigger: "User triggers a protected API action after idle period.",
    expectedBehavior: "API returns 401; frontend clears session and prompts re-login cleanly.",
    potentialFailure: "Silent failures or broken infinite retry loops.",
    impact: "Poor UX and confusion over unsaved work.",
    mitigation: "Detect 401 in centralized API client and redirect to /login with context.",
  },
  {
    id: "SIM-04",
    title: "Invalid input payload",
    category: "Validation",
    severity: "Medium",
    preconditions: "Malformed JSON, weak password, or invalid UUID reaches the API.",
    trigger: "Client sends non-UUID path param or oversized string field.",
    expectedBehavior: "Pydantic rejects with 422 and sanitized field error details.",
    potentialFailure: "500 unhandled exception or injection into downstream services.",
    impact: "Stability and security exposure.",
    mitigation: "Strict Pydantic v2 schemas and parameterized SQLAlchemy queries.",
  },
  {
    id: "SIM-05",
    title: "Concurrent requests",
    category: "Concurrency",
    severity: "High",
    preconditions: "Two tabs update or create the same user-scoped resource simultaneously.",
    trigger: "Race between SELECT check and INSERT statement.",
    expectedBehavior: "Database unique constraint guarantees only one insert succeeds (409).",
    potentialFailure: "Duplicate rows or unhandled IntegrityError returning 500.",
    impact: "Corrupted data invariants.",
    mitigation: "Catch IntegrityError, rollback transaction, return 409 Conflict.",
  },
  {
    id: "SIM-06",
    title: "Network timeout",
    category: "Resilience",
    severity: "High",
    preconditions: "External API or Redis hangs without closing the TCP socket.",
    trigger: "Request calls upstream client with no timeout configured.",
    expectedBehavior: "Request aborts within timeout budget and returns clean fallback/503.",
    potentialFailure: "Worker threads exhaust and stall the entire application.",
    impact: "Cascading downtime.",
    mitigation: "AbortController / socket_timeout on all outbound HTTP and Redis clients.",
  },
  {
    id: "SIM-07",
    title: "Unauthorized resource access",
    category: "Authorization",
    severity: "Critical",
    preconditions: "User B is authenticated with a valid token.",
    trigger: "User B requests a project or task ID belonging to User A.",
    expectedBehavior: "Backend verifies ownership and returns 403 Forbidden.",
    potentialFailure: "IDOR leaks another tenant's data.",
    impact: "Severe privacy and trust breach.",
    mitigation: "Enforce owner check in every service method and scope RAG retrieval by project_id.",
  },
  {
    id: "SIM-08",
    title: "Cache / Broker unavailable",
    category: "Infrastructure",
    severity: "High",
    preconditions: "Redis stops responding while PostgreSQL remains online.",
    trigger: "User submits a background job or loads /api/v1/ready.",
    expectedBehavior: "/ready returns 503; task submit returns 503; core DB reads keep working.",
    potentialFailure: "Unhandled RedisConnectionError crashes unrelated endpoints.",
    impact: "Wider outage than necessary.",
    mitigation: "Catch RedisError/KombuError explicitly and fail gracefully per feature.",
  },
];

export const SAMPLE_UIUX_FINDINGS: UiUxFinding[] = [
  {
    id: "UX-01",
    title: "Secondary muted text contrast could be higher on surface cards",
    category: "Contrast",
    severity: "Medium",
    viewport: "Both",
    component: "ProjectCard (sample)",
    description: "Ensure secondary metadata stays at or above WCAG AA 4.5:1 contrast on #FFFFFF cards.",
    suggestion: "Use #9CA3AF or lighter for body metadata rather than dim gray.",
  },
  {
    id: "UX-02",
    title: "Missing aria-label on icon-only refresh button",
    category: "Accessibility",
    severity: "High",
    viewport: "Both",
    component: "AuditToolbar (sample)",
    description: "Icon-only buttons without text or aria-label are announced ambiguously.",
    suggestion: "Add descriptive aria-label='Refresh audit status' on icon-only controls.",
  },
  {
    id: "UX-03",
    title: "Wide data table overflows 360px viewport without wrapper",
    category: "Responsive",
    severity: "Medium",
    viewport: "Mobile",
    component: "IssueTable (sample)",
    description: "Unwrapped tables push the entire document horizontally on narrow phones.",
    suggestion: "Wrap tables in overflow-x-auto or switch to stacked cards on small screens.",
  },
  {
    id: "UX-04",
    title: "Missing explicit label for promo code input",
    category: "Labels",
    severity: "Low",
    viewport: "Both",
    component: "CheckoutForm.tsx (sample)",
    description: "Placeholder text disappears on typing and is not a label substitute.",
    suggestion: "Pair <label htmlFor> with input id.",
  },
  {
    id: "UX-05",
    title: "Focus indicator suppressed on custom tab buttons",
    category: "Keyboard",
    severity: "High",
    viewport: "Desktop",
    component: "ImportTabs (sample)",
    description: "Removing outline without a focus-visible ring blocks keyboard users.",
    suggestion: "Use focus-visible:ring-2 focus-visible:ring-accent.",
  },
];

export const SAMPLE_SCAN_HISTORY: SampleScanRecord[] = [
  {
    id: "scan_sample_03",
    date: "2026-12-24 14:20 UTC",
    duration: "1m 42s",
    status: "Completed",
    totalIssues: 6,
    criticalCount: 2,
    highCount: 2,
    resolvedIssues: 3,
    commitHash: "a4f91c2",
  },
  {
    id: "scan_sample_02",
    date: "2026-12-21 09:05 UTC",
    duration: "1m 58s",
    status: "Completed",
    totalIssues: 9,
    criticalCount: 3,
    highCount: 3,
    resolvedIssues: 2,
    commitHash: "7c2d01e",
  },
  {
    id: "scan_sample_01",
    date: "2026-12-18 19:40 UTC",
    duration: "48s",
    status: "Partial",
    totalIssues: 11,
    criticalCount: 3,
    highCount: 4,
    resolvedIssues: 0,
    commitHash: "19be4aa",
  },
];

export const SAMPLE_CHAT_EXAMPLES = [
  {
    role: "user" as const,
    text: "Explain the authentication architecture in the sample repository.",
    citations: [],
  },
  {
    role: "assistant" as const,
    text: "In the sample repository, session tokens are verified by `verifySession()` in `src/auth/jwtMiddleware.ts`. However, note that sample issue `ISS-SAMPLE-005` flags an unsafe empty-string fallback for `JWT_SECRET`, and `OrderController.java` checks authentication without verifying order ownership (`ISS-SAMPLE-001`).",
    citations: ["src/auth/jwtMiddleware.ts:1-4", "src/controllers/OrderController.java:4-8"],
  },
];

export const SAMPLE_SEVERITY_DISTRIBUTION = [
  { severity: "Critical", count: 2, fill: "#B42318" },
  { severity: "High", count: 2, fill: "#C2410C" },
  { severity: "Medium", count: 1, fill: "#A16207" },
  { severity: "Low", count: 1, fill: "#5C6C75" },
  { severity: "Info", count: 0, fill: "#00684A" },
];
