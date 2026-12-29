"""Safe structured test report parsers (JUnit XML, Jest/Vitest JSON)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedTestCase:
    suite_name: str
    test_name: str
    status: str  # passed | failed | skipped | error
    duration_ms: float = 0.0
    failure_type: str = ""
    error_message: str = ""


def _safe_float(raw) -> float:
    try:
        return float(raw or 0.0)
    except (ValueError, TypeError):
        return 0.0


def parse_junit_xml(xml_text: str) -> list[ParsedTestCase]:
    """Parse JUnit/Surefire XML safely (rejects DTD/entity expansion)."""
    if not xml_text or "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    suites = [root] if root.tag == "testsuite" else root.findall(".//testsuite")
    out: list[ParsedTestCase] = []
    for suite in suites:
        suite_name = str(suite.attrib.get("name") or "")[:240]
        for tc in suite.findall("testcase"):
            name = str(tc.attrib.get("name") or "unknown")[:240]
            dur_ms = _safe_float(tc.attrib.get("time")) * 1000.0
            fail = tc.find("failure")
            err = tc.find("error")
            skip = tc.find("skipped")
            if fail is not None:
                out.append(ParsedTestCase(suite_name, name, "failed", dur_ms, str(fail.attrib.get("type") or "")[:120], str(fail.attrib.get("message") or fail.text or "")[:800]))
            elif err is not None:
                out.append(ParsedTestCase(suite_name, name, "error", dur_ms, str(err.attrib.get("type") or "")[:120], str(err.attrib.get("message") or err.text or "")[:800]))
            elif skip is not None:
                out.append(ParsedTestCase(suite_name, name, "skipped", dur_ms))
            else:
                out.append(ParsedTestCase(suite_name, name, "passed", dur_ms))
    return out


def parse_jest_or_vitest_json(raw_json: str) -> list[ParsedTestCase]:
    """Parse Jest/Vitest `--json` output into normalized test cases."""
    try:
        data = json.loads(raw_json or "{}")
    except json.JSONDecodeError:
        return []
    out: list[ParsedTestCase] = []
    for tr in data.get("testResults", []):
        suite_name = str(tr.get("name") or "")[:240]
        for ar in tr.get("assertionResults", []):
            raw_st = str(ar.get("status") or "").lower()
            status = "passed" if raw_st == "passed" else ("skipped" if raw_st in {"skipped", "pending", "todo"} else "failed")
            dur_ms = _safe_float(ar.get("duration"))
            msgs = ar.get("failureMessages") or []
            out.append(
                ParsedTestCase(
                    suite_name=suite_name,
                    test_name=str(ar.get("fullName") or ar.get("title") or "unknown")[:240],
                    status=status,
                    duration_ms=dur_ms,
                    failure_type="assertion" if status == "failed" else "",
                    error_message=str(msgs[0])[:800] if msgs else "",
                )
            )
    return out
