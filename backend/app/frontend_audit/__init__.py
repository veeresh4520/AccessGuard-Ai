"""AccessGuard AI — Phase 10: AI-Powered UI/UX and Accessibility Auditing Engine."""

from app.frontend_audit.policies.security_policy import (
    FRONTEND_AUDIT_POLICY_VERSION,
    detect_frontend_audit_capabilities,
    validate_frontend_audit_policy,
)

__all__ = [
    "FRONTEND_AUDIT_POLICY_VERSION",
    "detect_frontend_audit_capabilities",
    "validate_frontend_audit_policy",
]
