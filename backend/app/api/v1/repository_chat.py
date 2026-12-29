"""REST API endpoints for Phase 12 Repository AI Chat & Agentic RAG."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.llm.exceptions import LLMProviderNotConfiguredError
from app.llm.provider_factory import create_llm_provider
from app.models.ingestion import RepositorySnapshot
from app.models.project import Project
from app.models.repository_chat import (
    ChatConversation,
    ChatFeedback,
    ChatMessage,
    ChatMessageCitation,
)
from app.models.user import User
from app.repository_chat.orchestration.graph import build_chat_graph
from app.repository_chat.schemas.chat import (
    ChatFeedbackRequest,
    ChatMessageRequest,
    CreateConversationRequest,
    UpdateConversationRequest,
)

router = APIRouter(tags=["repository_chat"])


def _verify_project_owner(db: Session, project_id: uuid.UUID, user: User) -> Project:
    proj = db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    if proj.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this project.")
    return proj


def _verify_snapshot_in_project(db: Session, snapshot_id: uuid.UUID, project_id: uuid.UUID) -> RepositorySnapshot:
    snap = db.get(RepositorySnapshot, snapshot_id)
    if snap is None or snap.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Snapshot not found in project.")
    return snap


def _verify_conv_owner(db: Session, conversation_id: uuid.UUID, user: User) -> ChatConversation:
    conv = db.get(ChatConversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    if conv.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this conversation.")
    return conv


def _serialize_conv(c: ChatConversation) -> dict:
    return {
        "id": str(c.id),
        "project_id": str(c.project_id),
        "snapshot_id": str(c.snapshot_id),
        "title": c.title,
        "context_ref": c.context_ref_json,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _serialize_msg(db: Session, m: ChatMessage) -> dict:
    cites = list(
        db.execute(select(ChatMessageCitation).where(ChatMessageCitation.message_id == m.id)).scalars()
    )
    return {
        "id": str(m.id),
        "conversation_id": str(m.conversation_id),
        "snapshot_id": str(m.snapshot_id),
        "role": m.role,
        "content": m.content,
        "rewritten_query": m.rewritten_query,
        "intent": m.intent,
        "route": m.route,
        "generation_mode": m.generation_mode,
        "tool_traces": m.tool_traces_json,
        "citations": [
            {
                "citation_id": c.citation_id,
                "snapshot_id": c.snapshot_id,
                "evidence_type": c.evidence_type,
                "relative_path": c.relative_path,
                "start_line": c.start_line,
                "end_line": c.end_line,
                "symbol_name": c.symbol_name,
                "excerpt": c.excerpt,
                "validated": c.validated,
                "validation_note": c.validation_note,
            }
            for c in cites
        ],
        "total_tokens": m.total_tokens,
        "llm_provider": m.llm_provider,
        "llm_model": m.llm_model,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.post("/projects/{project_id}/conversations", status_code=status.HTTP_201_CREATED)
def create_conversation(
    project_id: uuid.UUID,
    payload: CreateConversationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    proj = _verify_project_owner(db, project_id, current_user)
    snap = _verify_snapshot_in_project(db, payload.snapshot_id, proj.id)
    conv = ChatConversation(
        project_id=proj.id,
        user_id=current_user.id,
        snapshot_id=snap.id,
        title=payload.title,
        context_ref_json=payload.context_ref,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _serialize_conv(conv)


@router.get("/projects/{project_id}/conversations")
def list_conversations(
    project_id: uuid.UUID,
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _verify_project_owner(db, project_id, current_user)
    rows = list(
        db.execute(
            select(ChatConversation)
            .where(ChatConversation.project_id == project_id, ChatConversation.user_id == current_user.id)
            .order_by(ChatConversation.updated_at.desc())
            .limit(limit)
        ).scalars()
    )
    return {"conversations": [_serialize_conv(c) for c in rows]}


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _serialize_conv(_verify_conv_owner(db, conversation_id, current_user))


@router.patch("/conversations/{conversation_id}")
def update_conversation(
    conversation_id: uuid.UUID,
    payload: UpdateConversationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = _verify_conv_owner(db, conversation_id, current_user)
    if payload.title is not None:
        conv.title = payload.title
    if payload.snapshot_id is not None:
        snap = _verify_snapshot_in_project(db, payload.snapshot_id, conv.project_id)
        conv.snapshot_id = snap.id
    db.commit()
    db.refresh(conv)
    return _serialize_conv(conv)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = _verify_conv_owner(db, conversation_id, current_user)
    db.delete(conv)
    db.commit()
    return None


@router.get("/conversations/{conversation_id}/messages")
def list_messages(
    conversation_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = _verify_conv_owner(db, conversation_id, current_user)
    rows = list(
        db.execute(
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conv.id)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(limit)
        ).scalars()
    )
    return {"messages": [_serialize_msg(db, m) for m in reversed(rows)]}


@router.post("/conversations/{conversation_id}/messages", status_code=status.HTTP_201_CREATED)
def send_message(
    conversation_id: uuid.UUID,
    payload: ChatMessageRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = _verify_conv_owner(db, conversation_id, current_user)

    idem_key = (payload.idempotency_key or "").strip() or None
    if idem_key:
        existing = (
            db.execute(
                select(ChatMessage).where(
                    ChatMessage.conversation_id == conv.id,
                    ChatMessage.role == "assistant",
                    ChatMessage.idempotency_key == idem_key,
                )
            )
            .scalars()
            .first()
        )
        if existing is not None:
            return _serialize_msg(db, existing)

    recent_rows = list(
        db.execute(
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conv.id, ChatMessage.snapshot_id == conv.snapshot_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(8)
        ).scalars()
    )
    history = [{"role": r.role, "content": r.content} for r in reversed(recent_rows)]

    user_msg = ChatMessage(
        conversation_id=conv.id,
        snapshot_id=conv.snapshot_id,
        role="user",
        content=payload.content,
        generation_mode="user",
        idempotency_key=idem_key,
    )
    db.add(user_msg)
    db.flush()

    provider = None
    if payload.use_llm:
        try:
            provider = create_llm_provider(get_settings())
        except LLMProviderNotConfiguredError:
            provider = None

    graph = build_chat_graph(
        db=db,
        project_id=conv.project_id,
        snapshot_id=conv.snapshot_id,
        user_id=current_user.id,
        provider=provider,
        max_tool_calls=payload.max_tool_calls,
    )
    state = graph.invoke({"question": payload.content, "history": history})
    cls = state.get("classification") or {}

    asst_msg = ChatMessage(
        conversation_id=conv.id,
        snapshot_id=conv.snapshot_id,
        role="assistant",
        content=state.get("answer") or "",
        rewritten_query=state.get("rewritten_question"),
        intent=cls.get("intent"),
        route=cls.get("route"),
        generation_mode=state.get("generation_mode") or "deterministic_evidence",
        tool_traces_json=state.get("tool_traces") or [],
        idempotency_key=idem_key,
        llm_provider=state.get("llm_provider"),
        llm_model=state.get("llm_model"),
        prompt_tokens=int(state.get("prompt_tokens") or 0),
        completion_tokens=int(state.get("completion_tokens") or 0),
        total_tokens=int(state.get("total_tokens") or 0),
    )
    db.add(asst_msg)
    db.flush()

    for c in state.get("citations") or []:
        db.add(
            ChatMessageCitation(
                message_id=asst_msg.id,
                citation_id=c["citation_id"],
                snapshot_id=c["snapshot_id"],
                evidence_type=c["evidence_type"],
                relative_path=c.get("relative_path"),
                start_line=c.get("start_line"),
                end_line=c.get("end_line"),
                symbol_name=c.get("symbol_name"),
                excerpt=str(c.get("excerpt") or "")[:400],
                validated=bool(c.get("validated", True)),
                validation_note=str(c.get("validation_note") or "")[:250],
            )
        )

    db.commit()
    db.refresh(asst_msg)
    return _serialize_msg(db, asst_msg)


@router.get("/messages/{message_id}/citations")
def get_message_citations(
    message_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = db.get(ChatMessage, message_id)
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    _verify_conv_owner(db, msg.conversation_id, current_user)
    cites = list(
        db.execute(select(ChatMessageCitation).where(ChatMessageCitation.message_id == msg.id)).scalars()
    )
    return {
        "message_id": str(msg.id),
        "citations": [
            {
                "citation_id": c.citation_id,
                "snapshot_id": c.snapshot_id,
                "evidence_type": c.evidence_type,
                "relative_path": c.relative_path,
                "start_line": c.start_line,
                "end_line": c.end_line,
                "symbol_name": c.symbol_name,
                "excerpt": c.excerpt,
                "validated": c.validated,
                "validation_note": c.validation_note,
            }
            for c in cites
        ],
    }


@router.post("/messages/{message_id}/feedback", status_code=status.HTTP_201_CREATED)
def submit_feedback(
    message_id: uuid.UUID,
    payload: ChatFeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = db.get(ChatMessage, message_id)
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    _verify_conv_owner(db, msg.conversation_id, current_user)
    fb = ChatFeedback(
        message_id=msg.id,
        user_id=current_user.id,
        rating=payload.rating,
        comment=payload.comment,
    )
    db.add(fb)
    db.commit()
    return {"id": str(fb.id), "message_id": str(msg.id), "rating": fb.rating}
