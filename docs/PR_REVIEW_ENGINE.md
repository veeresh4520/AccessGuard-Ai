# PR Review Engine (Phase 13)

- **Diff Parser (`diff_parser.py`):** Extracts exact `RIGHT`-side line numbers from unified diff hunks (`@@ -a,b +c,d @@`) and handles added, modified, deleted, renamed, binary, and truncated diffs.
- **Finding Classification (`review_engine.py`):** Compares stable fingerprints (`new`, `existing`, `no_longer_observed`). Findings whose line is not inside a changed hunk are marked `inline_mappable=False` and included in the review summary rather than inventing a diff position.
- **Check Run Policy:** Returns `failure` only when newly introduced findings match `fail_check_on_severities` (default: `critical`, `high`).
- **Sanitization:** Strips secrets and neutralizes `@mentions` and `<script>` tags before formatting Markdown.
