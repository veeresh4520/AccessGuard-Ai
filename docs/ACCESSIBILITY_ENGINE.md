# Accessibility Engine (Phase 10)

Deterministic rules implemented in `backend/app/frontend_audit/scanners/html_a11y_scanner.py`:

| Rule ID | WCAG Reference | Severity | Detects |
| --- | --- | --- | --- |
| `img-alt` | WCAG 2.2 1.1.1 (A) | `high` | `<img>` missing `alt` attribute |
| `label` | WCAG 2.2 1.3.1 / 4.1.2 (A) | `high` | `<input>`/`<select>`/`<textarea>` without `<label for>`, `aria-label`, or `aria-labelledby` |
| `button-name` | WCAG 2.2 4.1.2 (A) | `critical` | Empty `<button>` without discernible text or `aria-label`/`title` |
| `aria-roles` | WCAG 2.2 4.1.2 (A) | `medium` | Invalid WAI-ARIA `role` token |
| `duplicate-id` | WCAG 2.2 4.1.1 (A) | `medium` | Duplicate DOM `id` values breaking label/ARIA refs |
| `horizontal-overflow` | WCAG 2.2 1.4.10 Reflow (AA) | `medium` | Fixed inline width >900px without `overflow-x: auto/scroll` |
| `broken-internal-link` | Navigation | `high` | Internal `<a href="/...">` missing from discovered routes |

Automated checks never claim full WCAG 2.2 AA compliance — manual screen-reader and keyboard review remain required.
