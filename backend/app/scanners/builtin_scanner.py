"""Zero-dependency deterministic baseline static scanner (never executes repo code).

Always redacts secret values so raw credentials never enter findings, logs, or LLM prompts.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

from app.scanners.base import ScannerFinding, ScannerRunResult

BUILTIN_SCANNER_VERSION = "1.0.0"

_SECRET_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "secret_aws_access_key",
        "Possible hardcoded AWS access key ID",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    ),
    (
        "secret_private_key",
        "Possible embedded private key header",
        re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"),
    ),
    (
        "secret_hardcoded_credential",
        "Possible hardcoded password or API key literal",
        re.compile(
            r"""(?i)\b(?:password|passwd|api_key|apikey|secret_key|access_token)\b\s*[:=]\s*["']([^"'\s]{8,})["']"""
        ),
    ),
]

_CODE_PATTERNS: list[tuple[str, str, str, str, str, re.Pattern[str]]] = [
    (
        "sql_string_concat",
        "injection",
        "high",
        "Potential SQL injection via string concatenation",
        "high",
        re.compile(r"""(?i)\b(SELECT|INSERT|UPDATE|DELETE)\b[^;\n]{0,120}(?:\+\s*[a-zA-Z_]|f["']|\$\{)"""),
    ),
    (
        "dangerous_eval",
        "injection",
        "high",
        "Dynamic code execution via eval() or new Function()",
        "medium",
        re.compile(r"\b(?:eval\s*\(|new\s+Function\s*\()"),
    ),
    (
        "command_exec",
        "injection",
        "high",
        "Potential OS command execution risk",
        "medium",
        re.compile(r"""(?:\bRuntime\.getRuntime\(\)\.exec\s*\(|\bchild_process\.exec\s*\(|\bsubprocess\.\w+\([^)]*shell\s*=\s*True)"""),
    ),
    (
        "react_dangerously_set_html",
        "input_validation",
        "medium",
        "Use of dangerouslySetInnerHTML without verified sanitization",
        "medium",
        re.compile(r"\bdangerouslySetInnerHTML\b"),
    ),
    (
        "empty_catch_block",
        "exception_handling",
        "low",
        "Empty catch block silently swallows exceptions",
        "medium",
        re.compile(r"\bcatch\s*\([^)]*\)\s*\{\s*\}"),
    ),
    (
        "negative_balance_check_missing",
        "business_logic",
        "medium",
        "Balance subtraction detected — verify negative/overdraft guards exist",
        "low",
        re.compile(r"(?i)\bbalance\s*-=\s*amount\b"),
    ),
]

_SCANNABLE_EXTS = {
    ".java", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".env", ".yml", ".yaml", ".properties", ".json"
}


def _redact_line(line: str, pattern: re.Pattern[str]) -> str:
    if pattern.groups >= 1:
        return pattern.sub(lambda m: m.group(0).replace(m.group(1), "[REDACTED]"), line)
    return pattern.sub("[REDACTED]", line)


def run_builtin_scanner(snapshot_root: Path, eligible_files: list[str]) -> ScannerRunResult:
    t0 = time.perf_counter()
    findings: list[ScannerFinding] = []
    scanned = 0
    root_resolved = snapshot_root.resolve()

    for rel in eligible_files:
        suffix = Path(rel).suffix.lower()
        name = Path(rel).name.lower()
        if suffix not in _SCANNABLE_EXTS and not name.startswith(".env"):
            continue
        candidate = (snapshot_root / rel).resolve()
        try:
            candidate.relative_to(root_resolved)
        except ValueError:
            continue
        if not candidate.is_file() or candidate.stat().st_size > 1_048_576:
            continue

        try:
            text = candidate.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        scanned += 1
        lines = text.splitlines()
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped or len(stripped) > 2000:
                continue

            for rule_id, title, pat in _SECRET_PATTERNS:
                m = pat.search(line)
                if not m:
                    continue
                lower_line = line.lower()
                # Ignore obvious placeholders / env lookups
                if any(tok in lower_line for tok in ("example", "placeholder", "changeme", "os.getenv", "process.env", "your_")):
                    continue
                redacted = _redact_line(stripped[:220], pat)
                findings.append(
                    ScannerFinding(
                        scanner="accessguard_builtin",
                        rule_id=rule_id,
                        category="secret_exposure",
                        severity="critical",
                        title=title,
                        message=f"{title}. Raw secret value has been redacted.",
                        relative_path=rel.replace("\\", "/"),
                        start_line=idx,
                        end_line=idx,
                        excerpt=redacted,
                        confidence="medium",
                        metadata={"redacted": True, "cloud_transfer_blocked": True},
                    )
                )

            if suffix in {".java", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py"}:
                for rule_id, category, severity, title, confidence, pat in _CODE_PATTERNS:
                    if pat.search(line):
                        findings.append(
                            ScannerFinding(
                                scanner="accessguard_builtin",
                                rule_id=rule_id,
                                category=category,
                                severity=severity,  # type: ignore[arg-type]
                                title=title,
                                message=f"Deterministic pattern matched rule `{rule_id}`.",
                                relative_path=rel.replace("\\", "/"),
                                start_line=idx,
                                end_line=idx,
                                excerpt=stripped[:240],
                                confidence=confidence,  # type: ignore[arg-type]
                                metadata={"rule_family": "builtin_regex"},
                            )
                        )

        # Multi-line empty catch check for JS/TS/Java
        if suffix in {".java", ".js", ".jsx", ".ts", ".tsx"}:
            for m in re.finditer(r"\bcatch\s*\([^)]*\)\s*\{\s*\n\s*\}", text):
                line_no = text.count("\n", 0, m.start()) + 1
                findings.append(
                    ScannerFinding(
                        scanner="accessguard_builtin",
                        rule_id="empty_catch_block_multiline",
                        category="exception_handling",
                        severity="low",
                        title="Empty multiline catch block silently swallows exceptions",
                        message="Exceptions are caught without logging, recovery, or rethrowing.",
                        relative_path=rel.replace("\\", "/"),
                        start_line=line_no,
                        end_line=line_no + 1,
                        excerpt=m.group(0)[:160],
                        confidence="medium",
                    )
                )

    return ScannerRunResult(
        scanner="accessguard_builtin",
        version=BUILTIN_SCANNER_VERSION,
        status="completed",
        findings=findings,
        files_scanned=scanned,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
