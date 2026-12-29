# Failure Simulation Engine (Phase 9)

AccessGuard AI's Phase 9 engine discovers application dependencies, generates structured chaos experiment plans, enforces fail-closed safety policies, executes approved disposable synthetic fixtures, evaluates deterministic invariants, measures latency/recovery metrics, and persists auditable reports.

## Architecture

- **Schemas:** `backend/app/simulation/schemas/simulation.py`
- **Safety Policy:** `backend/app/simulation/policies/safety_policy.py` (`SIMULATION_POLICY_VERSION = "1.0.0"`)
- **Scenario Registry (14 typed scenarios):** `backend/app/simulation/scenarios/registry.py`
- **Dependency Discovery (Phase 3 symbols/endpoints):** `backend/app/simulation/services/dependency_discovery.py`
- **Controlled Fault Injector:** `backend/app/simulation/injectors/controlled_injector.py`
- **Metrics & Percentiles:** `backend/app/simulation/metrics/collector.py` (`tail_latency_reliable = sample_size >= 20`)
- **Deterministic Invariant & Verdict Evaluators:** `backend/app/simulation/evaluators/invariants.py`, `verdict.py`
- **Disposable Synthetic Fixtures:** `backend/app/simulation/fixtures/synthetic_apps.py`
- **LangGraph Orchestration:** `backend/app/simulation/orchestration/graph.py`
- **Planning & Analysis Agents:** `backend/app/simulation/agents/planner.py`, `analyst.py`
- **Worker & APIs:** `backend/app/workers/simulation_tasks.py`, `backend/app/api/v1/simulations.py`
- **Migration:** `backend/migrations/versions/0009_phase9_simulations.py`
- **Frontend UI:** `frontend/components/simulation/ResilienceLabPanel.tsx` (`/simulations`)

## Execution Boundary

- `trusted_fixture`: Enabled for approved synthetic fixtures (`SUPPORTED_FIXTURES`).
- `untrusted_repository`: **Disabled (fail-closed `execution_unavailable`)** until gVisor (`runsc`) or microVM isolation is installed and verified.
- Forbidden targets blocked deterministically: AccessGuard control-plane DB/Redis/backend/worker, real payment gateways, external URLs, private/loopback IPs, shell metacharacters.
