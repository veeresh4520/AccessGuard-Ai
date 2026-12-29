"""Normalized deterministic static scanner data structures."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class ScannerFinding:
    scanner: str
    rule_id: str
    category: str
    severity: Literal["critical", "high", "medium", "low", "informational"]
    title: str
    message: str
    relative_path: str
    start_line: int
    end_line: int
    excerpt: str
    confidence: Literal["high", "medium", "low"] = "medium"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ScannerRunResult:
    scanner: str
    version: str
    status: Literal["completed", "unavailable", "failed"]
    findings: list[ScannerFinding] = field(default_factory=list)
    files_scanned: int = 0
    duration_ms: float = 0.0
    error: str | None = None
