"""Controlled in-process fault injector for approved disposable synthetic fixtures."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from app.simulation.injectors.base import FaultInjector, FaultState
from app.simulation.policies.safety_policy import is_forbidden_target
from app.simulation.schemas.simulation import FaultParameters


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ControlledFixtureInjector(FaultInjector):
    """Manages fault activation/deactivation exclusively on disposable synthetic fixtures."""

    def __init__(self, mechanism: str = "controlled_fixture_injector") -> None:
        self.mechanism = mechanism
        self._state = FaultState(mechanism=mechanism)
        self._activated_perf: float | None = None

    def discover_capabilities(self) -> dict[str, Any]:
        return {
            "mechanism": self.mechanism,
            "supports_latency": True,
            "supports_errors": True,
            "supports_malformed": True,
            "supports_timeouts": True,
            "supports_host_network": False,
        }

    def check_preconditions(self, target_identifier: str, scenario_type: str) -> tuple[bool, str | None]:
        forbidden, reason = is_forbidden_target(target_identifier)
        if forbidden:
            return False, reason
        if not scenario_type:
            return False, "Scenario type is required."
        return True, None

    def activate(self, target_identifier: str, scenario_type: str, params: FaultParameters) -> FaultState:
        ok, err = self.check_preconditions(target_identifier, scenario_type)
        if not ok:
            self._state = FaultState(
                active=False,
                scenario_type=scenario_type,
                target_identifier=target_identifier,
                mechanism=self.mechanism,
                error=err,
            )
            raise ValueError(err or "Preconditions failed.")
        self._activated_perf = time.perf_counter()
        self._state = FaultState(
            active=True,
            scenario_type=scenario_type,
            target_identifier=target_identifier,
            mechanism=self.mechanism,
            parameters=params.model_dump(),
            activated_at=_utc_iso(),
            cleaned_up=False,
        )
        return self._state

    def inspect_state(self) -> FaultState:
        return self._state

    def deactivate(self) -> FaultState:
        if self._state.active:
            self._state.active = False
            self._state.deactivated_at = _utc_iso()
            if self._activated_perf is not None:
                self._state.duration_ms = round((time.perf_counter() - self._activated_perf) * 1000, 2)
        return self._state

    def cleanup(self) -> FaultState:
        self.deactivate()
        self._state.cleaned_up = True
        return self._state
