"""Bounded static route discovery for Next.js App/Pages Router and static HTML."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.frontend_audit.schemas.frontend_audit import DiscoveredRoute
from app.models.source_file import SourceFile

_PAGE_FILE_RE = re.compile(r"(?:^|/)(?:src/)?app(?P<seg>/.*)?/page\.(?:tsx|jsx|ts|js)$")
_PAGES_ROUTER_RE = re.compile(r"(?:^|/)(?:src/)?pages(?P<seg>/.*)\.(?:tsx|jsx|ts|js)$")
_ROUTE_GROUP_RE = re.compile(r"/\([^/]+\)")


def _normalize_app_route(segment: str) -> tuple[str, str]:
    cleaned = _ROUTE_GROUP_RE.sub("", segment or "")
    route = cleaned if cleaned else "/"
    if not route.startswith("/"):
        route = "/" + route
    route_type = "dynamic" if ("[" in route and "]" in route) else "static"
    return route, route_type


def discover_static_routes(db: Session, snapshot_id: uuid.UUID, *, max_routes: int = 30) -> list[DiscoveredRoute]:
    files = list(
        db.execute(
            select(SourceFile.relative_path)
            .where(SourceFile.snapshot_id == snapshot_id, SourceFile.is_excluded.is_(False))
            .order_by(SourceFile.relative_path.asc())
            .limit(1000)
        ).scalars()
    )
    routes: list[DiscoveredRoute] = []
    seen: set[str] = set()

    for raw in files:
        norm = raw.replace("\\", "/")
        m_app = _PAGE_FILE_RE.search(norm)
        if m_app:
            route, rtype = _normalize_app_route(m_app.group("seg") or "")
            if route not in seen:
                seen.add(route)
                routes.append(
                    DiscoveredRoute(
                        route_path=route,
                        source_file=norm,
                        route_type=rtype,  # type: ignore[arg-type]
                        status="skipped" if rtype == "dynamic" else "discovered",
                        skip_reason="Dynamic route parameter requires approved synthetic fixture data."
                        if rtype == "dynamic"
                        else None,
                    )
                )
            continue

        m_pages = _PAGES_ROUTER_RE.search(norm)
        if m_pages and not any(x in norm for x in ("/_app.", "/_document.", "/api/")):
            seg = re.sub(r"/index$", "", m_pages.group("seg")) or "/"
            route, rtype = _normalize_app_route(seg)
            if route not in seen:
                seen.add(route)
                routes.append(
                    DiscoveredRoute(
                        route_path=route,
                        source_file=norm,
                        route_type=rtype,  # type: ignore[arg-type]
                        status="skipped" if rtype == "dynamic" else "discovered",
                        skip_reason="Dynamic route parameter requires approved synthetic fixture data."
                        if rtype == "dynamic"
                        else None,
                    )
                )
            continue

        if norm.lower().endswith(".html"):
            route = "/" + norm.lstrip("/")
            if route not in seen:
                seen.add(route)
                routes.append(DiscoveredRoute(route_path=route, source_file=norm, route_type="static", status="discovered"))

        if len(routes) >= max_routes:
            break

    return routes
