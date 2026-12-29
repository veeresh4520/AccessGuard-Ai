"""Strict Pydantic v2 schemas for Phase 10 UI/UX & Accessibility Auditing."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ExecutionMode = Literal["trusted_fixture", "untrusted_repository"]
FrontendFindingSeverity = Literal["critical", "high", "medium", "low", "informational"]
SourceMappingConfidence = Literal["confirmed", "probable", "ambiguous", "unresolved"]
EvidenceStatus = Literal["confirmed_observation", "inferred_cause", "subjective_suggestion"]


class ViewportProfile(BaseModel):
    name: str
    width: int = Field(ge=320, le=3840)
    height: int = Field(ge=480, le=2160)


DEFAULT_VIEWPORTS: list[ViewportProfile] = [
    ViewportProfile(name="mobile-375", width=375, height=812),
    ViewportProfile(name="mobile-390", width=390, height=844),
    ViewportProfile(name="tablet-768", width=768, height=1024),
    ViewportProfile(name="desktop-1440", width=1440, height=900),
]


class FrameworkDetectionResult(BaseModel):
    framework: str = "unknown"
    supported: bool = False
    build_system: str | None = None
    entry_points: list[str] = Field(default_factory=list)
    layout_components: list[str] = Field(default_factory=list)
    page_components: list[str] = Field(default_factory=list)
    styling_systems: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class DiscoveredRoute(BaseModel):
    route_path: str
    source_file: str
    route_type: Literal["static", "dynamic", "nested", "layout", "discovered_link"] = "static"
    status: Literal["discovered", "visited", "skipped", "unsupported"] = "discovered"
    skip_reason: str | None = None
    http_status: int | None = None


class ResponsiveIssueSchema(BaseModel):
    route: str
    viewport: str
    issue_type: str
    element_locator: str
    detail: str
    intentional_override_checked: bool = True


class PerformanceMetricsSchema(BaseModel):
    route: str
    viewport: str
    browser_version: str = "unavailable"
    measurement_method: Literal["laboratory_browser", "static_estimate", "unavailable"] = "unavailable"
    fcp_ms: float | None = None
    lcp_ms: float | None = None
    cls: float | None = None
    ttfb_ms: float | None = None
    tbt_ms: float | None = None
    navigation_ms: float | None = None
    resource_count: int | None = None
    transferred_bytes: int | None = None
    long_tasks: int | None = None
    sample_count: int = 0
    note: str = "Laboratory measurements differ from real-user field metrics (INP != TBT)."


class VisualObservationSchema(BaseModel):
    observation: str
    region: str
    evidence: str
    user_impact: str
    suggested_improvement: str
    confidence: Literal["high", "medium", "low"] = "low"
    subjective: bool = True
    manual_review_required: bool = True


class FrontendFindingCandidate(BaseModel):
    fingerprint: str = ""
    category: str
    rule_id: str
    severity: FrontendFindingSeverity
    confidence: Literal["high", "medium", "low"] = "high"
    title: str
    route: str
    viewport: str = "desktop-1440"
    element_locator: str = ""
    dom_evidence: str = ""
    expected_behavior: str = ""
    observed_behavior: str = ""
    reproduction_steps: list[str] = Field(default_factory=list)
    source_path: str | None = None
    source_line: int | None = None
    source_mapping_confidence: SourceMappingConfidence = "unresolved"
    user_impact: str = ""
    suggested_correction: str = ""
    wcag_references: list[str] = Field(default_factory=list)
    evidence_status: EvidenceStatus = "confirmed_observation"
    manual_review_required: bool = True
    limitations: str = "Automated checks do not guarantee full WCAG 2.2 AA compliance."
    affected_routes: list[str] = Field(default_factory=list)
    affected_viewports: list[str] = Field(default_factory=list)


class BrowserCapabilities(BaseModel):
    policy_version: str
    python_playwright_available: bool
    node_playwright_available: bool
    axe_core_available: bool
    chromium_available: bool
    trusted_fixture_enabled: bool
    untrusted_repository_enabled: bool
    untrusted_reason: str
    visual_ai_available: bool
    visual_ai_reason: str
    supported_frameworks: list[str]
    allowed_actions: list[str]
    blocked_targets_summary: list[str]


class CreateFrontendAuditRequest(BaseModel):
    execution_mode: ExecutionMode = "trusted_fixture"
    authorized: bool = False
    allow_external_screenshot_transfer: bool = False
    fixture_id: str | None = Field(default=None, max_length=80)
    approved_origin: str | None = Field(default=None, max_length=200)
    viewports: list[ViewportProfile] | None = None
    max_routes: int = Field(default=20, ge=1, le=50)
    enable_visual_ai: bool = False
    idempotency_key: str | None = Field(default=None, max_length=120)
