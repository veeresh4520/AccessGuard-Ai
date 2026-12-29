"""Strict Pydantic v2 schemas for Phase 11 Architecture Intelligence."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

NodeType = Literal[
    "system",
    "container",
    "module",
    "package",
    "file",
    "class",
    "method",
    "endpoint",
    "external_dependency",
]

RelationshipType = Literal[
    "IMPORTS",
    "CALLS",
    "DECLARES",
    "EXTENDS",
    "IMPLEMENTS",
    "INJECTS",
    "HANDLES_ROUTE",
    "USES_COMPONENT",
    "READS_DATABASE",
    "WRITES_DATABASE",
    "USES_CACHE",
    "CALLS_EXTERNAL_API",
    "PUBLISHES_EVENT",
    "CONSUMES_EVENT",
    "DEPENDS_ON",
    "BELONGS_TO",
]

LayerType = Literal[
    "presentation",
    "api",
    "application",
    "domain",
    "service",
    "repository",
    "infrastructure",
    "persistence",
    "integration",
    "configuration",
    "background_processing",
    "testing",
    "unknown",
    "ambiguous",
]

ConfidenceLevel = Literal["confirmed", "inferred", "unresolved"]


class ArchitectureNodeSchema(BaseModel):
    node_id: str
    node_type: NodeType
    display_name: str
    qualified_name: str
    module: str = ""
    package: str = ""
    layer: LayerType = "unknown"
    technology: str = ""
    source_path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    parent_node_id: str | None = None
    is_synthetic_group: bool = False
    confidence: ConfidenceLevel = "confirmed"
    fan_in: int = 0
    fan_out: int = 0
    instability: float | None = None


class ArchitectureEdgeSchema(BaseModel):
    source_id: str
    target_id: str
    relationship_type: RelationshipType
    confidence: ConfidenceLevel = "confirmed"
    resolution_status: str = "complete"
    source_path: str | None = None
    start_line: int | None = None
    evidence: str = ""


class CycleGroupSchema(BaseModel):
    cycle_id: str
    members: list[str]
    path: list[str]
    relationship_types: list[str] = Field(default_factory=list)
    impact: str = "Tight circular coupling complicates testing, refactoring, and modular builds."
    suggestion: str = "Apply Dependency Inversion (introduce an interface) or extract shared logic."


class SCCGroupSchema(BaseModel):
    scc_id: str
    members: list[str]
    size: int
    has_self_loop: bool = False


class ImpactResultSchema(BaseModel):
    target_node_id: str
    max_depth: int
    direct_dependents: list[str] = Field(default_factory=list)
    indirect_dependents: list[str] = Field(default_factory=list)
    direct_dependencies: list[str] = Field(default_factory=list)
    limitations: str = (
        "Static reverse-graph traversal indicates potential impact only; it does not prove every reachable node will fail."
    )


class ArchitectureMetricsSummary(BaseModel):
    node_count: int = 0
    edge_count: int = 0
    file_count: int = 0
    module_count: int = 0
    package_count: int = 0
    endpoint_count: int = 0
    scc_count: int = 0
    cyclic_group_count: int = 0
    cross_module_edges: int = 0
    layer_violation_count: int = 0
    unresolved_relationships: int = 0
    is_dag: bool = True
    topological_order_sample: list[str] = Field(default_factory=list)
    per_node_metrics: dict[str, dict[str, Any]] = Field(default_factory=dict)


class ArchitectureRuleSchema(BaseModel):
    rule_id: str
    name: str
    source_layer: LayerType
    target_layer: LayerType
    relationship_types: list[str] = Field(default_factory=lambda: ["IMPORTS", "CALLS", "DEPENDS_ON"])
    severity: Literal["critical", "high", "medium", "low"] = "medium"
    rationale: str
    exceptions: list[str] = Field(default_factory=list)
    version: str = "1.0.0"


class ArchitectureViolationSchema(BaseModel):
    rule_id: str
    rule_name: str
    severity: str
    source_node_id: str
    target_node_id: str
    source_layer: str
    target_layer: str
    relationship_type: str
    source_path: str | None = None
    start_line: int | None = None
    rationale: str


class CreateArchitectureAnalysisRequest(BaseModel):
    rules: list[ArchitectureRuleSchema] = Field(default_factory=list)
    layer_overrides: dict[str, LayerType] = Field(default_factory=dict)
    max_nodes: int = Field(default=500, ge=10, le=5000)
    idempotency_key: str | None = Field(default=None, max_length=120)


class CompareArchitecturesRequest(BaseModel):
    base_snapshot_id: uuid.UUID
    head_snapshot_id: uuid.UUID
