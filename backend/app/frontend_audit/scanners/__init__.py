from app.frontend_audit.scanners.html_a11y_scanner import (
    compute_frontend_fingerprint,
    deduplicate_frontend_findings,
    scan_html_document,
)

__all__ = ["compute_frontend_fingerprint", "deduplicate_frontend_findings", "scan_html_document"]
