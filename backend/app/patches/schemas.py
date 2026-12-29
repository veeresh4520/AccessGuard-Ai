"""Strict Pydantic schemas for Phase 7 repair plans, structured edits, and critic reviews."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class StructuredEdit(BaseModel):
    edit_id: str = ""
    file_path: str = Field(min_length=1, max_length=1024)
    expected_file_hash: str = Field(min_length=64, max_length=64)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    expected_original_text: str = ""
    replacement_text: str = ""
    change_reason: str = Field(default="", max_length=600)


class RepairPlan(BaseModel):
    root_cause: str = ""
    repair_strategy: str = ""
    affected_files: list[str] = Field(default_factory=list)
    affected_symbols: list[str] = Field(default_factory=list)
    compatibility_constraints: list[str] = Field(default_factory=list)
    potential_side_effects: list[str] = Field(default_factory=list)
    suggested_tests: list[str] = Field(default_factory=list)
    uncertainty: str = ""
    insufficient_context: bool = False

    @field_validator("uncertainty", mode="before")
    @classmethod
    def _coerce_uncertainty(cls, v):
        if v is None or v is False:
            return ""
        if v is True:
            return "Model indicated uncertainty."
        if isinstance(v, list):
            return "; ".join(str(x) for x in v)
        return str(v)


class PatchCriticResult(BaseModel):
    decision: Literal["accepted", "revision_required", "rejected", "insufficient_context"] = "accepted"
    rationale: str = ""
    observations: list[str] = Field(default_factory=list)
    uncertainty: str = "Static review only; runtime verification has not been executed."

    @field_validator("uncertainty", mode="before")
    @classmethod
    def _coerce_critic_uncertainty(cls, v):
        if v is None or v is False:
            return ""
        if v is True:
            return "Model indicated uncertainty."
        if isinstance(v, list):
            return "; ".join(str(x) for x in v)
        return str(v)
