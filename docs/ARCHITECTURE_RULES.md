# Declarative Architecture Rules (Phase 11)

Default rules in `backend/app/architecture/rules/rule_engine.py` (zero executable user code):

1. `layer-api-no-persistence` (`medium`) — API handlers should not directly import/call persistence models or migrations.
2. `layer-domain-no-infrastructure` (`high`) — Domain logic must stay independent of infrastructure (Dependency Inversion).
3. `layer-presentation-no-persistence` (`high`) — UI presentation components must not directly access persistence schemas.

Each rule supports explicit `exceptions` (node IDs or `source->target` pairs) and projects may supply custom declarative rule sets per analysis request.
