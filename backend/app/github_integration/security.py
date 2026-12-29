"""Webhook HMAC-SHA256 verification and safe Markdown sanitization."""

from __future__ import annotations

import hashlib
import hmac
import re

_MENTION_RE = re.compile(r"(?<![\w])@([A-Za-z0-9-]+)")
_SECRET_ASSIGN_RE = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|private[_-]?key)\s*[:=]\s*['\"]?([A-Za-z0-9_/\-+=.]{8,})['\"]?"
)
_BARE_TOKEN_RE = re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,})\b")


def verify_webhook_signature(raw_body: bytes, signature_header: str | None, secret: str) -> tuple[bool, str]:
    """Verify X-Hub-Signature-256 against the exact raw HTTP body in constant time.

    Never reconstruct JSON before calling this function.
    """
    if not secret:
        return False, "webhook_secret_not_configured"
    if not signature_header:
        return False, "missing_signature"
    if not signature_header.startswith("sha256="):
        return False, "unsupported_signature_scheme"
    provided_sig = signature_header.split("=", 1)[1].strip()
    if not provided_sig:
        return False, "empty_signature"

    expected_sig = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, provided_sig):
        return False, "invalid_signature"
    return True, "ok"


def sanitize_review_markdown(text: str) -> str:
    """Prevent accidental @mentions, HTML injection, and secret disclosure in GitHub comments."""
    cleaned = _SECRET_ASSIGN_RE.sub(lambda m: f"{m.group(1)}=[REDACTED]", str(text or ""))
    cleaned = _BARE_TOKEN_RE.sub("[REDACTED_TOKEN]", cleaned)
    # Neutralize @mentions using backtick wrapper
    cleaned = _MENTION_RE.sub(r"`@\1`", cleaned)
    cleaned = cleaned.replace("<script", "&lt;script").replace("</script", "&lt;/script")
    return cleaned[:4000]
