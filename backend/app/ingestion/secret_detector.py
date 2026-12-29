import re
from pathlib import PurePosixPath

_SENSITIVE_FILENAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    ".env.staging",
    "id_rsa",
    "id_dsa",
    "id_ed25519",
    "credentials.json",
    "service-account.json",
    ".npmrc",
    ".pypirc",
}

_SENSITIVE_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"}

_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Private key header", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("AWS access key pattern", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token pattern", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("OpenAI/Stripe-like key pattern", re.compile(r"\bsk-(?:live-|test-|proj-)?[A-Za-z0-9]{20,}\b")),
]


def detect_sensitive_file(relative_path: str, text_sample: str | None = None) -> tuple[bool, str | None]:
    """Identify sensitive files or secret patterns WITHOUT ever returning raw secret values."""
    p = PurePosixPath(relative_path)
    name = p.name.lower()
    ext = p.suffix.lower()

    is_example = name == ".env.example" or name.endswith(".example")

    if not is_example:
        if name in _SENSITIVE_FILENAMES or name.startswith(".env."):
            return True, "Sensitive environment or credential file"

        if ext in _SENSITIVE_EXTENSIONS:
            return True, "Private key or certificate file"

    if text_sample:
        for label, pattern in _SECRET_PATTERNS:
            if pattern.search(text_sample):
                return True, f"Detected potential secret ({label})"

    return False, None
