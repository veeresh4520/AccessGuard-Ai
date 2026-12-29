"""Deterministic HTML/DOM accessibility, responsive, and link scanner (stdlib html.parser)."""

from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser

from app.frontend_audit.schemas.frontend_audit import FrontendFindingCandidate

_VALID_ARIA_ROLES = frozenset(
    {
        "alert", "alertdialog", "application", "article", "banner", "button", "checkbox", "dialog",
        "document", "feed", "figure", "form", "grid", "heading", "img", "link", "list", "listitem",
        "main", "menu", "menubar", "menuitem", "navigation", "none", "option", "presentation",
        "progressbar", "radio", "radiogroup", "region", "row", "search", "searchbox", "separator",
        "slider", "spinbutton", "status", "switch", "tab", "table", "tablist", "tabpanel", "textbox",
        "timer", "toolbar", "tooltip", "tree", "treeitem",
    }
)


def compute_frontend_fingerprint(cand: FrontendFindingCandidate) -> str:
    raw = f"{cand.rule_id}:{cand.category}:{cand.source_path or ''}:{cand.element_locator}:{cand.title.lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def deduplicate_frontend_findings(
    candidates: list[FrontendFindingCandidate],
) -> list[FrontendFindingCandidate]:
    by_fp: dict[str, FrontendFindingCandidate] = {}
    for c in candidates:
        fp = c.fingerprint or compute_frontend_fingerprint(c)
        c.fingerprint = fp
        if fp not in by_fp:
            c.affected_routes = [c.route] if c.route else []
            c.affected_viewports = [c.viewport] if c.viewport else []
            by_fp[fp] = c
        else:
            existing = by_fp[fp]
            if c.route and c.route not in existing.affected_routes:
                existing.affected_routes.append(c.route)
            if c.viewport and c.viewport not in existing.affected_viewports:
                existing.affected_viewports.append(c.viewport)
    return list(by_fp.values())


class _DOMInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.labels_for: set[str] = set()
        self.ids: dict[str, list[int]] = {}
        self.images: list[tuple[dict[str, str | None], int]] = []
        self.inputs: list[tuple[dict[str, str | None], int]] = []
        self.buttons: list[dict] = []
        self.links: list[tuple[dict[str, str | None], int]] = []
        self.roles: list[tuple[str, str, int]] = []
        self.headings: list[tuple[int, int]] = []
        self.styles: list[tuple[str, str, int]] = []
        self._current_btn: dict | None = None
        self._label_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        line, _ = self.getpos()
        attr_map = {k.lower(): v for k, v in attrs}
        t = tag.lower()
        el_id = attr_map.get("id")
        if el_id:
            self.ids.setdefault(el_id, []).append(line)
        role = attr_map.get("role")
        if role:
            self.roles.append((t, role.strip().lower(), line))
        style = attr_map.get("style")
        if style:
            self.styles.append((t, style, line))
        if t == "label":
            self._label_depth += 1
            if attr_map.get("for"):
                self.labels_for.add(attr_map["for"] or "")
        elif t == "img":
            self.images.append((attr_map, line))
            if self._current_btn is not None and (attr_map.get("alt") or "").strip():
                self._current_btn["text"] += " " + (attr_map.get("alt") or "").strip()
        elif t in {"input", "select", "textarea"} and (attr_map.get("type") or "").lower() not in {
            "hidden", "submit", "button", "reset", "image"
        }:
            attr_map["__tag__"] = t
            attr_map["__wrapped_label__"] = "1" if self._label_depth > 0 else ""
            self.inputs.append((attr_map, line))
        elif t == "button":
            self._current_btn = {"attrs": attr_map, "text": "", "line": line}
        elif t == "a":
            self.links.append((attr_map, line))
        elif t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.headings.append((int(t[1]), line))

    def handle_data(self, data: str) -> None:
        if self._current_btn is not None:
            self._current_btn["text"] += data

    def handle_endtag(self, tag: str) -> None:
        tl = tag.lower()
        if tl == "label" and self._label_depth > 0:
            self._label_depth -= 1
        elif tl == "button" and self._current_btn is not None:
            self.buttons.append(self._current_btn)
            self._current_btn = None


def scan_html_document(
    html: str,
    *,
    route: str = "/",
    source_path: str | None = None,
    known_routes: set[str] | None = None,
    viewport: str = "desktop-1440",
) -> list[FrontendFindingCandidate]:
    """Deterministically detect WCAG 2.2 AA, responsive overflow, and broken internal links."""
    parser = _DOMInspector()
    parser.feed(html or "")
    findings: list[FrontendFindingCandidate] = []
    conf = "confirmed" if source_path else "unresolved"

    # 1. Missing img alt attribute
    for attrs, line in parser.images:
        if "alt" not in attrs:
            findings.append(
                FrontendFindingCandidate(
                    category="accessibility",
                    rule_id="img-alt",
                    severity="high",
                    title="Image missing alt attribute",
                    route=route,
                    viewport=viewport,
                    element_locator=f"img[src='{attrs.get('src', '')}']",
                    dom_evidence=f"<img src=\"{attrs.get('src', '')}\">",
                    expected_behavior="Every <img> must include a descriptive alt attribute (or alt=\"\" if decorative).",
                    observed_behavior="No alt attribute present.",
                    reproduction_steps=[f"Open route {route}", "Inspect <img> element in accessibility tree."],
                    source_path=source_path,
                    source_line=line,
                    source_mapping_confidence=conf,
                    user_impact="Screen reader users cannot understand the image content.",
                    suggested_correction='Add alt="Meaningful description" or alt="" for decorative images.',
                    wcag_references=["WCAG 2.2 1.1.1 (Level A)"],
                )
            )

    # 2. Form inputs without label / aria-label / aria-labelledby
    for attrs, line in parser.inputs:
        tag_name = attrs.get("__tag__") or "input"
        el_id = attrs.get("id") or ""
        has_label = bool(
            attrs.get("__wrapped_label__")
            or (el_id and el_id in parser.labels_for)
            or (attrs.get("aria-label") or "").strip()
            or (attrs.get("aria-labelledby") or "").strip()
        )
        if not has_label:
            findings.append(
                FrontendFindingCandidate(
                    category="accessibility",
                    rule_id="label",
                    severity="high",
                    title="Form control missing accessible label",
                    route=route,
                    viewport=viewport,
                    element_locator=f"{tag_name}[name='{attrs.get('name') or el_id}']",
                    dom_evidence=f"<{tag_name} id=\"{el_id}\" name=\"{attrs.get('name', '')}\">",
                    expected_behavior="Form controls must have an associated <label for=...> or aria-label.",
                    observed_behavior="No label or ARIA label detected.",
                    reproduction_steps=[f"Open route {route}", "Focus the input control with keyboard/screen reader."],
                    source_path=source_path,
                    source_line=line,
                    source_mapping_confidence=conf,
                    user_impact="Assistive technology users cannot identify the purpose of the input.",
                    suggested_correction="Associate a visible <label htmlFor=...> element with this control.",
                    wcag_references=["WCAG 2.2 1.3.1 (Level A)", "WCAG 2.2 4.1.2 (Level A)"],
                )
            )

    # 3. Buttons without accessible name
    for btn in parser.buttons:
        attrs = btn["attrs"]
        name = (btn["text"] or "").strip() or (attrs.get("aria-label") or "").strip() or (attrs.get("title") or "").strip()
        if not name:
            findings.append(
                FrontendFindingCandidate(
                    category="accessibility",
                    rule_id="button-name",
                    severity="critical",
                    title="Button missing accessible name",
                    route=route,
                    viewport=viewport,
                    element_locator=f"button[id='{attrs.get('id', '')}']",
                    dom_evidence="<button></button>",
                    expected_behavior="Buttons must have discernible text or an aria-label.",
                    observed_behavior="Empty button with no accessible name.",
                    reproduction_steps=[f"Open route {route}", "Tab to the icon/empty button."],
                    source_path=source_path,
                    source_line=btn["line"],
                    source_mapping_confidence=conf,
                    user_impact="Screen readers announce only 'button' with no purpose.",
                    suggested_correction='Add visible text or aria-label="Action description".',
                    wcag_references=["WCAG 2.2 4.1.2 (Level A)"],
                )
            )

    # 4. Invalid ARIA roles
    for tag, role, line in parser.roles:
        if role not in _VALID_ARIA_ROLES:
            findings.append(
                FrontendFindingCandidate(
                    category="accessibility",
                    rule_id="aria-roles",
                    severity="medium",
                    title=f"Invalid ARIA role '{role}'",
                    route=route,
                    viewport=viewport,
                    element_locator=f"{tag}[role='{role}']",
                    dom_evidence=f'<{tag} role="{role}">',
                    expected_behavior="ARIA role must be a valid WAI-ARIA role token.",
                    observed_behavior=f"Unknown role '{role}'.",
                    reproduction_steps=[f"Open route {route}", f"Inspect <{tag} role=\"{role}\">."],
                    source_path=source_path,
                    source_line=line,
                    source_mapping_confidence=conf,
                    user_impact="Assistive technologies ignore or misinterpret invalid roles.",
                    suggested_correction="Use native semantic HTML or a valid WAI-ARIA role.",
                    wcag_references=["WCAG 2.2 4.1.2 (Level A)"],
                )
            )

    # 5. Duplicate DOM IDs
    for el_id, lines in parser.ids.items():
        if len(lines) > 1:
            findings.append(
                FrontendFindingCandidate(
                    category="accessibility",
                    rule_id="duplicate-id",
                    severity="medium",
                    title=f"Duplicate DOM id '{el_id}'",
                    route=route,
                    viewport=viewport,
                    element_locator=f"#{el_id}",
                    dom_evidence=f"id=\"{el_id}\" appears at lines {lines}",
                    expected_behavior="Element IDs should be unique within the document.",
                    observed_behavior=f"ID appears {len(lines)} times.",
                    reproduction_steps=[f"Open route {route}", f"Query all elements matching #{el_id}."],
                    source_path=source_path,
                    source_line=lines[1],
                    source_mapping_confidence=conf,
                    user_impact="Breaks label/ARIA references (aria-labelledby, htmlFor).",
                    suggested_correction="Ensure every element uses a unique id.",
                    wcag_references=["WCAG 2.2 4.1.1 (Level A)"],
                )
            )

    # 6. Fixed oversized width causing horizontal overflow on mobile (ignore intentional overflow-x: auto)
    for tag, style, line in parser.styles:
        low = style.lower()
        if "overflow-x: auto" in low or "overflow-x:auto" in low or "overflow-x: scroll" in low:
            continue
        m_width = re.search(r"(?<![a-z-])width\s*:\s*(\d+)px", low)
        if m_width and int(m_width.group(1)) > 900:
            findings.append(
                FrontendFindingCandidate(
                    category="responsive",
                    rule_id="horizontal-overflow",
                    severity="medium",
                    title=f"Fixed wide container ({m_width.group(1)}px) risks horizontal overflow",
                    route=route,
                    viewport="mobile-375",
                    element_locator=f"{tag}[style*='width']",
                    dom_evidence=f'<{tag} style="{style[:120]}">',
                    expected_behavior="Layouts should fit mobile viewports or wrap wide content in overflow-x-auto.",
                    observed_behavior=f"Inline fixed width {m_width.group(1)}px without horizontal scroll container.",
                    reproduction_steps=[f"Open route {route} at 375x812 viewport."],
                    source_path=source_path,
                    source_line=line,
                    source_mapping_confidence=conf,
                    user_impact="Mobile users must scroll horizontally to reach content or controls.",
                    suggested_correction="Replace fixed px width with responsive width (w-full max-w-*) or overflow-x-auto.",
                    wcag_references=["WCAG 2.2 1.4.10 Reflow (Level AA)"],
                )
            )

    # 7. Broken internal links (when known_routes provided)
    if known_routes is not None:
        for attrs, line in parser.links:
            href = (attrs.get("href") or "").strip()
            if href.startswith("/") and not href.startswith("//"):
                clean = href.split("?", 1)[0].split("#", 1)[0]
                if clean not in known_routes:
                    findings.append(
                        FrontendFindingCandidate(
                            category="navigation",
                            rule_id="broken-internal-link",
                            severity="high",
                            title=f"Broken internal link '{clean}'",
                            route=route,
                            viewport=viewport,
                            element_locator=f"a[href='{href}']",
                            dom_evidence=f'<a href="{href}">',
                            expected_behavior="Internal links must resolve to an existing route.",
                            observed_behavior=f"Target route '{clean}' is not in discovered routes.",
                            reproduction_steps=[f"Open route {route}", f"Click link to '{clean}'."],
                            source_path=source_path,
                            source_line=line,
                            source_mapping_confidence=conf,
                            user_impact="Users hit a 404 dead end.",
                            suggested_correction="Fix href target or implement the missing route.",
                            wcag_references=[],
                        )
                    )

    for f in findings:
        f.fingerprint = compute_frontend_fingerprint(f)
    return findings
