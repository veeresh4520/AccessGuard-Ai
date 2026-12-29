"""Declarative architectural rule evaluator (zero executable user rules)."""

from __future__ import annotations

import networkx as nx

from app.architecture.schemas.architecture import ArchitectureRuleSchema, ArchitectureViolationSchema

DEFAULT_ARCHITECTURE_RULES: list[ArchitectureRuleSchema] = [
    ArchitectureRuleSchema(
        rule_id="layer-api-no-persistence",
        name="API layer must not directly depend on persistence models/migrations",
        source_layer="api",
        target_layer="persistence",
        severity="medium",
        rationale="Keep HTTP handlers decoupled from storage schemas via a service layer.",
    ),
    ArchitectureRuleSchema(
        rule_id="layer-domain-no-infrastructure",
        name="Domain layer must not depend on infrastructure",
        source_layer="domain",
        target_layer="infrastructure",
        severity="high",
        rationale="Preserve Dependency Inversion so domain logic stays framework-independent.",
    ),
    ArchitectureRuleSchema(
        rule_id="layer-presentation-no-persistence",
        name="Presentation layer must not directly access persistence",
        source_layer="presentation",
        target_layer="persistence",
        severity="high",
        rationale="UI components should communicate through API contracts rather than DB schemas.",
    ),
]


def evaluate_architecture_rules(
    graph: nx.MultiDiGraph,
    rules: list[ArchitectureRuleSchema] | None = None,
) -> list[ArchitectureViolationSchema]:
    active_rules = rules if rules is not None else DEFAULT_ARCHITECTURE_RULES
    violations: list[ArchitectureViolationSchema] = []

    for u, v, data in graph.edges(data=True):
        rt = data.get("relationship_type", "DEPENDS_ON")
        if rt == "BELONGS_TO":
            continue
        src_layer = graph.nodes[u].get("layer", "unknown")
        tgt_layer = graph.nodes[v].get("layer", "unknown")
        pair_key = f"{u}->{v}"
        for rule in active_rules:
            if src_layer == rule.source_layer and tgt_layer == rule.target_layer and rt in rule.relationship_types:
                if pair_key in rule.exceptions or u in rule.exceptions or v in rule.exceptions:
                    continue
                violations.append(
                    ArchitectureViolationSchema(
                        rule_id=rule.rule_id,
                        rule_name=rule.name,
                        severity=rule.severity,
                        source_node_id=u,
                        target_node_id=v,
                        source_layer=src_layer,
                        target_layer=tgt_layer,
                        relationship_type=rt,
                        source_path=data.get("source_path"),
                        start_line=data.get("start_line"),
                        rationale=rule.rationale,
                    )
                )
    return violations
