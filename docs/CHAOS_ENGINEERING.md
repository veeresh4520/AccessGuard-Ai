# Chaos Engineering Principles in AccessGuard AI

1. **Steady-State Hypothesis:** Every experiment executes a healthy baseline (`baseline_ok`) before injecting a fault. If the baseline fails, verdict is `baseline_failed` — never blamed on the fault.
2. **Minimal Blast Radius:** Only disposable `fixture:*` or `disposable:*` targets are permitted. Production services, payment gateways, host networking, and AccessGuard control-plane infrastructure are blocked by policy.
3. **Deterministic Invariants & Verdicts:** Invariants (non-negative inventory, zero duplicate charges, balance conservation, zero unauthorized mutations, recovery health) and final verdicts are computed deterministically; LLMs cannot override them.
4. **Guaranteed Cleanup:** `ControlledFixtureInjector.cleanup()` runs in `finally` on every execution path, including cancellations and exceptions.
5. **Honest Limitations:** Passing a synthetic chaos fixture proves resilience only for the tested scenario and parameters — never that an entire application is production-ready.
