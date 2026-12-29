"""New-vs-existing finding classifier, inline diff mapper, and GitHub Check Run policy."""

from __future__ import annotations

from app.github_integration.schemas import CheckRunSummary, ClassifiedFinding, DiffFileSchema
from app.github_integration.security import sanitize_review_markdown


def classify_pr_findings(
    *,
    base_fingerprints: set[str],
    head_findings: list[dict],
    diff_files: list[DiffFileSchema],
) -> list[ClassifiedFinding]:
    """Distinguish newly introduced vs existing findings using stable fingerprints."""
    diff_by_path = {df.path: df for df in diff_files}
    results: list[ClassifiedFinding] = []
    head_fps: set[str] = set()

    for f in head_findings:
        fp = str(f.get("fingerprint") or "")
        if not fp:
            continue
        head_fps.add(fp)
        path = f.get("relative_path") or f.get("path")
        line = int(f["start_line"]) if f.get("start_line") is not None else None
        classification = "existing" if fp in base_fingerprints else "new"

        df = diff_by_path.get(str(path)) if path else None
        inline_ok = bool(df is not None and line is not None and line in df.valid_right_lines)

        title = str(f.get("title") or "Potential issue")
        severity = str(f.get("severity") or "medium").lower()
        root_cause = str(f.get("root_cause") or f.get("description") or "")
        suggested = str(f.get("suggested_fix") or "")
        body = sanitize_review_markdown(
            f"**[{severity.upper()}] {title}**\n\n"
            f"- **Classification:** `{classification}`\n"
            f"- **Root cause:** {root_cause}\n"
            f"- **Suggested correction:** {suggested or 'Review and remediate.'}\n"
            f"- _Note: Static evidence-based review; runtime verification not claimed._"
        )
        results.append(
            ClassifiedFinding(
                fingerprint=fp,
                classification=classification,  # type: ignore[arg-type]
                severity=severity,
                title=title,
                path=path,
                line=line,
                inline_mappable=inline_ok,
                body_markdown=body,
            )
        )

    for old_fp in sorted(base_fingerprints - head_fps):
        results.append(
            ClassifiedFinding(
                fingerprint=old_fp,
                classification="no_longer_observed",
                severity="informational",
                title="Previously observed finding not detected on head revision",
                inline_mappable=False,
                body_markdown="Previously observed finding was not detected on head (does not alone prove fixed).",
            )
        )

    return results


def build_check_run_summary(
    classified: list[ClassifiedFinding],
    *,
    fail_on_severities: list[str] | None = None,
    head_sha: str = "",
) -> CheckRunSummary:
    thresholds = {s.lower() for s in (["critical", "high"] if fail_on_severities is None else fail_on_severities)}
    by_sev: dict[str, int] = {}
    new_blocking = 0
    for c in classified:
        if c.classification == "no_longer_observed":
            continue
        by_sev[c.severity] = by_sev.get(c.severity, 0) + 1
        if c.classification == "new" and c.severity in thresholds:
            new_blocking += 1

    conclusion = "failure" if new_blocking > 0 else "success"
    title = (
        f"AccessGuard found {new_blocking} new blocking finding(s)"
        if new_blocking > 0
        else "AccessGuard PR review passed policy threshold"
    )
    summary = (
        f"Analyzed commit `{head_sha[:12]}`. Counts by severity: {by_sev}. "
        "Note: a passing check does not guarantee the application is bug-free."
    )
    return CheckRunSummary(
        conclusion=conclusion,  # type: ignore[arg-type]
        title=title,
        summary=summary,
        findings_by_severity=by_sev,
        details={"new_blocking_count": new_blocking, "head_sha": head_sha},
    )
