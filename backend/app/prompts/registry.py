"""Versioned prompt registry with SHA-256 checksums for reproducible agent runs."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_PROMPTS_ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class PromptTemplate:
    name: str
    version: str
    system_prompt: str
    output_schema_version: str
    checksum: str


@lru_cache(maxsize=32)
def get_prompt(agent_name: str, version: str = "v1") -> PromptTemplate:
    path = _PROMPTS_ROOT / agent_name / f"{version}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Prompt template not found: {agent_name}/{version}")
    content = path.read_text(encoding="utf-8").strip()
    checksum = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return PromptTemplate(
        name=agent_name,
        version=version,
        system_prompt=content,
        output_schema_version="1.0",
        checksum=checksum,
    )


def list_prompts(version: str = "v1") -> list[PromptTemplate]:
    names = ("supervisor", "bug_detection", "security", "edge_case", "performance", "critic")
    return [get_prompt(n, version=version) for n in names]
