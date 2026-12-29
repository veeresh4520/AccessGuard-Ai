"""Controlled fault injector abstraction (no unrestricted shell/host-network commands)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.simulation.schemas.simulation import FaultParameters


@dataclass
class FaultState:
    active: bool = False
    scenario_type: str = ""
    target_identifier: str = ""
    mechanism: str = "controlled_fixture"
    parameters: dict[str, Any] = field(default_factory=dict)
    activated_at: str | None = None
    deactivated_at: str | None = None
    duration_ms: float | None = None
    cleaned_up: bool = False
    error: str | None = None


class FaultInjector(ABC):
    """Abstract fault injector strictly scoped to experiment-owned disposable resources."""

    @abstractmethod
    def discover_capabilities(self) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def check_preconditions(self, target_identifier: str, scenario_type: str) -> tuple[bool, str | None]:
        raise NotImplementedError

    @abstractmethod
    def activate(self, target_identifier: str, scenario_type: str, params: FaultParameters) -> FaultState:
        raise NotImplementedError

    @abstractmethod
    def inspect_state(self) -> FaultState:
        raise NotImplementedError

    @abstractmethod
    def deactivate(self) -> FaultState:
        raise NotImplementedError

    @abstractmethod
    def cleanup(self) -> FaultState:
        raise NotImplementedError
