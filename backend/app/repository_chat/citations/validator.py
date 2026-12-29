"""Deterministic citation validator ensuring cited paths belong to the authorized snapshot."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.source_file import SourceFile
from app.repository_chat.schemas.chat import ChatCitationSchema


def validate_citations(
    db: Session,
    snapshot_id: uuid.UUID,
    citations: list[ChatCitationSchema],
) -> list[ChatCitationSchema]:
    known_paths = {
        p.replace("\\", "/")
        for p in db.execute(select(SourceFile.relative_path).where(SourceFile.snapshot_id == snapshot_id)).scalars()
    }
    validated: list[ChatCitationSchema] = []
    for c in citations:
        if c.snapshot_id != str(snapshot_id):
            c.validated = False
            c.validation_note = "Snapshot mismatch rejected."
            continue
        if c.relative_path:
            norm = c.relative_path.replace("\\", "/")
            if norm not in known_paths:
                c.validated = False
                c.validation_note = f"Cited file '{norm}' does not exist in snapshot."
            else:
                c.validated = True
                c.validation_note = "Verified against snapshot SourceFile registry."
        else:
            c.validated = True
            c.validation_note = "Non-file structured evidence record."
        validated.append(c)
    return validated
