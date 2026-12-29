"""Approved synthetic frontend fixtures (deliberately buggy & clean negative controls)."""

from __future__ import annotations

from typing import Any

SUPPORTED_FRONTEND_FIXTURES = frozenset(
    {
        "a11y_buggy_form",
        "a11y_clean_form",
        "responsive_overflow_bug",
        "responsive_scroll_container_ok",
        "broken_nav_app",
    }
)

_FIXTURES: dict[str, dict[str, Any]] = {
    "a11y_buggy_form": {
        "framework": "Static HTML/CSS",
        "known_routes": {"/", "/login"},
        "pages": [
            {
                "route": "/login",
                "source_path": "public/login.html",
                "html": (
                    "<main>"
                    "<img src='/logo.png'>"
                    "<form>"
                    "<input id='email' name='email' type='email'>"
                    "<input id='email' name='confirm' type='email'>"
                    "<button></button>"
                    "<div role='superwidget'>Help</div>"
                    "</form>"
                    "</main>"
                ),
            }
        ],
    },
    "a11y_clean_form": {
        "framework": "Static HTML/CSS",
        "known_routes": {"/", "/login"},
        "pages": [
            {
                "route": "/login",
                "source_path": "public/login.html",
                "html": (
                    "<main>"
                    "<img src='/logo.png' alt='AccessGuard logo'>"
                    "<form>"
                    "<label for='email'>Email</label>"
                    "<input id='email' name='email' type='email'>"
                    "<button type='submit'>Sign in</button>"
                    "<div role='status'>Ready</div>"
                    "</form>"
                    "</main>"
                ),
            }
        ],
    },
    "responsive_overflow_bug": {
        "framework": "Static HTML/CSS",
        "known_routes": {"/"},
        "pages": [
            {
                "route": "/",
                "source_path": "public/index.html",
                "html": "<main><div style='width: 1400px;'>Wide table</div></main>",
            }
        ],
    },
    "responsive_scroll_container_ok": {
        "framework": "Static HTML/CSS",
        "known_routes": {"/"},
        "pages": [
            {
                "route": "/",
                "source_path": "public/index.html",
                "html": "<main><div style='overflow-x: auto; width: 1400px;'>Scrollable table</div></main>",
            }
        ],
    },
    "broken_nav_app": {
        "framework": "Static HTML/CSS",
        "known_routes": {"/", "/about"},
        "pages": [
            {
                "route": "/",
                "source_path": "public/index.html",
                "html": "<nav><a href='/about'>About</a><a href='/missing-page'>Missing</a></nav>",
            }
        ],
    },
}


def get_frontend_fixture(fixture_id: str) -> dict[str, Any] | None:
    return _FIXTURES.get(fixture_id)
