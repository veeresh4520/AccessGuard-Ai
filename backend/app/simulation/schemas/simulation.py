"""Strict Pydantic v2 schemas for Phase 9 Failure Simulation and Chaos Engineering."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

ExecutionMode = Literal["trusted_fixture", "untrusted_repository"]

DependencyKind = Literal[
    "database",
    "cache",
    "http_client",
    "external_api",
    "payment",
    "message_queue",
    "background_worker",
    "auth_service",
    "file_storage",
    "shared_state",
    "transaction_boundary",
]

DependencyConfidence = Literal["confirmed", "inferred", "unresolved"]

ScenarioType = Literal[
    "db_connection_failure",
    "db_timeout",
    "http_latency",
    "http_timeout",
    "http_error_response",
    "http_malformed_response",
    "duplicate_requests",
    "concurrent_requests",
    "partial_transaction_failure",
    "cache_unavailable",
    "stale_cache_data",
    "expired_auth_token",
    "worker_interruption",
    "resource_exhaustion",
]

SimulationVerdict = Literal[
    "resilient_for_tested_scenario",
    "graceful_degradation_observed",
    "resilience_weakness_detected",
    "invariant_violation_detected",
    "recovery_failed",
    "baseline_failed",
    "inconclusive",
    "unsupported",
    "execution_unavailable",
    "security_policy_blocked",
    "cancelled",
]


class DiscoveredDependency(BaseModel):
    id: str
    kind: DependencyKind
    name: str
    confidence: DependencyConfidence
    relative_path: str
    start_line: int = 1
    end_line: int = 1
    symbol_name: str | None = None
    evidence_note: str
    active_usage_confirmed: bool = False


class ScenarioDefinition(BaseModel):
    scenario_type: ScenarioType
    title: str
    description: str
    supported_modes: list[ExecutionMode]
    required_dependencies: list[DependencyKind]
    preconditions: list[str]
    allowed_parameters: list[str]
    safety_restrictions: list[str]
    execution_strategy: str
    expected_observations: list[str]
    cleanup_strategy: str


class InvariantSpec(BaseModel):
    invariant_id: str
    name: str
    description: str
    assertion_type: Literal[
        "non_negative_value",
        "max_value",
        "exact_value",
        "no_duplicates",
        "zero_unauthorized_mutations",
        "atomic_balance_conservation",
        "no_partial_state",
        "recovery_health",
    ]
    field_name: str
    threshold: float | int | bool | None = None
    source_assumption: str


class InvariantResultSchema(BaseModel):
    invariant_id: str
    name: str
    status: Literal["passed", "failed", "inconclusive", "skipped"]
    expected: Any = None
    actual: Any = None
    evidence: str = ""
    message: str = ""


class FaultParameters(BaseModel):
    latency_ms: int = Field(default=0, ge=0, le=10000)
    http_status: int | None = Field(default=None, ge=400, le=599)
    failure_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    duration_seconds: float = Field(default=5.0, ge=0.1, le=60.0)
    malformed_payload: bool = False
    timeout_ms: int = Field(default=1000, ge=50, le=30000)


class WorkloadParameters(BaseModel):
    concurrency: int = Field(default=1, ge=1, le=32)
    total_requests: int = Field(default=10, ge=1, le=200)
    idempotency_key: str | None = Field(default=None, max_length=120)
    repeat_runs: int = Field(default=1, ge=1, le=5)


class ExperimentSpec(BaseModel):
    experiment_id: str
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    scenario_type: ScenarioType
    affected_dependency: str
    affected_symbols: list[str] = Field(default_factory=list)
    source_evidence: list[dict[str, Any]] = Field(default_factory=list)
    hypothesis: str
    expected_steady_state: str
    fault_parameters: FaultParameters = Field(default_factory=FaultParameters)
    workload_parameters: WorkloadParameters = Field(default_factory=WorkloadParameters)
    expected_behavior: str
    application_invariants: list[InvariantSpec] = Field(default_factory=list)
    observation_period_seconds: float = Field(default=5.0, ge=0.5, le=60.0)
    recovery_expectations: str
    resource_budget: dict[str, Any] = Field(
        default_factory=lambda: {"max_concurrency": 32, "max_requests": 200, "max_memory_mb": 512}
    )
    execution_deadline_seconds: int = Field(default=60, ge=1, le=180)
    cleanup_requirements: list[str] = Field(
        default_factory=lambda: ["Deactivate active fault injector", "Dispose temporary fixture state"]
    )
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(
        default_factory=lambda: ["Applies only to tested disposable scenario; does not prove production readiness."]
    )


class ExperimentProposalSchema(BaseModel):
    proposal_id: str
    scenario_type: ScenarioType
    title: str
    affected_dependency: str
    affected_symbols: list[str] = Field(default_factory=list)
    why_relevant: str
    expected_behavior: str
    invariant_summary: str
    required_evidence: str
    assumptions: list[str] = Field(default_factory=list)
    requires_clarification: bool = False
    supported_in_trusted_mode: bool = True
    suggested_fixture_id: str | None = None
    default_fault_parameters: FaultParameters = Field(default_factory=FaultParameters)
    default_workload_parameters: WorkloadParameters = Field(default_factory=WorkloadParameters)


class PhaseMetricsSchema(BaseModel):
    phase: Literal["baseline", "fault", "recovery"]
    request_count: int = 0
    success_count: int = 0
    failure_count: int = 0
    status_codes: dict[str, int] = Field(default_factory=dict)
    error_rate: float = 0.0
    avg_latency_ms: float | None = None
    median_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    p99_latency_ms: float | None = None
    retry_count: int = 0
    duplicate_operations: int = 0
    sample_size: int = 0
    tail_latency_reliable: bool = False
    measurement_source: Literal["measured", "estimated", "unavailable"] = "measured"


class RecoveryResultSchema(BaseModel):
    fault_removed: bool = False
    health_restored: bool = False
    invariants_restored: bool = False
    recovery_mode: Literal["automatic", "requires_intervention", "failed", "not_tested"] = "not_tested"
    recovery_duration_ms: float | None = None
    residual_issues: list[str] = Field(default_factory=list)


class CapabilitiesResponse(BaseModel):
    policy_version: str
    trusted_fixture_enabled: bool
    untrusted_repository_enabled: bool
    untrusted_reason: str
    toxiproxy_available: bool
    wiremock_available: bool
    docker_available: bool
    supported_scenarios: list[ScenarioDefinition]
    blocked_targets_summary: list[str]


class CreateSimulationPlanRequest(BaseModel):
    use_llm: bool = False
    focus_scenarios: list[ScenarioType] | None = None


class StartSimulationRequest(BaseModel):
    scenario_type: str
    execution_mode: ExecutionMode = "trusted_fixture"
    authorized: bool = False
    target_identifier: str = Field(default="fixture:default", min_length=3, max_length=120)
    fixture_id: str | None = Field(default=None, max_length=80)
    fault_parameters: FaultParameters = Field(default_factory=FaultParameters)
    workload_parameters: WorkloadParameters = Field(default_factory=WorkloadParameters)
    execution_deadline_seconds: int = Field(default=60, ge=1, le=180)
    hypothesis: str = Field(default="", max_length=600)
    expected_behavior: str = Field(default="", max_length=600)
    idempotency_key: str | None = Field(default=None, max_length=120)


class SimulationPlanDetailResponse(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    status: str
    policy_version: str
    planning_mode: str
    dependencies: list[DiscoveredDependency]
    proposals: list[ExperimentProposalSchema]
    llm_provider: str | None = None
    llm_model: str | None = None
    total_tokens: int = 0
    created_at: str
