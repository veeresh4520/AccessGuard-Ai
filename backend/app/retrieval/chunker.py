import hashlib
import math
import re
import uuid
from dataclasses import dataclass

from app.models.intelligence import CodeSymbol

_CAMEL_RE = re.compile(r"([a-z0-9])([A-Z])")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")

_PREFERRED_SYMBOL_TYPES = {
    "method",
    "constructor",
    "function",
    "react_component",
    "class",
    "interface",
    "enum",
}


def estimate_tokens(text: str) -> int:
    """Deterministic lightweight token estimate (~4 chars per token for code)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def split_identifiers(text: str) -> str:
    """Expand camelCase and snake_case tokens for better keyword/FTS & subword matching."""
    expanded: list[str] = []
    for tok in _TOKEN_RE.findall(text):
        parts = _CAMEL_RE.sub(r"\1 \2", tok).replace("_", " ").lower().split()
        expanded.append(tok.lower())
        expanded.extend(parts)
    return " ".join(dict.fromkeys(expanded))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


@dataclass
class ChunkDraft:
    source_file_id: uuid.UUID
    symbol_id: uuid.UUID | None
    relative_path: str
    language: str
    qualified_symbol_name: str | None
    chunk_type: str
    start_line: int  # 1-based inclusive
    end_line: int    # 1-based inclusive
    content: str
    embedding_text: str
    search_text: str
    content_hash: str
    embedding_input_hash: str
    token_count: int
    chunking_config_version: str


def _make_draft(
    *,
    source_file_id: uuid.UUID,
    symbol_id: uuid.UUID | None,
    relative_path: str,
    language: str,
    qualified_symbol_name: str | None,
    chunk_type: str,
    start_line: int,
    end_line: int,
    content: str,
    chunking_config_version: str,
    embedding_model: str,
    embedding_model_version: str,
    embedding_dimension: int,
) -> ChunkDraft:
    header = f"File: {relative_path}\nLanguage: {language}\n"
    if qualified_symbol_name:
        header += f"Symbol: {qualified_symbol_name} ({chunk_type})\n"
    embedding_text = f"{header}\n{content}"
    search_text = f"{split_identifiers(relative_path)} {split_identifiers(qualified_symbol_name or '')} {split_identifiers(content)}"
    content_hash = sha256_text(content)
    # Include model, version, dimension, and chunking config in reuse cache key
    emb_key = f"{embedding_model}|{embedding_model_version}|{embedding_dimension}|{chunking_config_version}|{embedding_text}"
    return ChunkDraft(
        source_file_id=source_file_id,
        symbol_id=symbol_id,
        relative_path=relative_path,
        language=language,
        qualified_symbol_name=qualified_symbol_name,
        chunk_type=chunk_type,
        start_line=start_line,
        end_line=end_line,
        content=content,
        embedding_text=embedding_text,
        search_text=search_text[:20000],
        content_hash=content_hash,
        embedding_input_hash=sha256_text(emb_key),
        token_count=estimate_tokens(content),
        chunking_config_version=chunking_config_version,
    )


def _split_line_window(
    lines: list[str],
    start_idx: int,  # 0-based
    end_idx: int,    # 0-based inclusive
    max_tokens: int,
    overlap_lines: int,
) -> list[tuple[int, int]]:
    """Split a large line span into overlapping windows respecting max_tokens."""
    windows: list[tuple[int, int]] = []
    cur = start_idx
    while cur <= end_idx:
        acc_tokens = 0
        win_end = cur
        while win_end <= end_idx:
            t = estimate_tokens(lines[win_end] + "\n")
            if acc_tokens + t > max_tokens and win_end > cur:
                break
            acc_tokens += t
            win_end += 1
        actual_end = max(cur, win_end - 1)
        windows.append((cur, actual_end))
        if actual_end >= end_idx:
            break
        cur = max(cur + 1, actual_end - overlap_lines + 1)
    return windows


def chunk_source_file(
    *,
    source_file_id: uuid.UUID,
    relative_path: str,
    language: str,
    text: str,
    symbols: list[CodeSymbol],
    max_tokens: int = 450,
    overlap_lines: int = 4,
    chunking_config_version: str = "1.0.0",
    embedding_model: str = "local-hash-code-v1",
    embedding_model_version: str = "1.0.0",
    embedding_dimension: int = 384,
) -> list[ChunkDraft]:
    """Structure-aware chunker using Phase 3 symbol boundaries with line-window fallback."""
    if not text or not text.strip():
        return []

    lines = text.splitlines()
    total_lines = len(lines)
    if total_lines == 0:
        return []

    drafts: list[ChunkDraft] = []
    seen_spans: set[tuple[int, int, str]] = set()

    def _emit(
        sym_id: uuid.UUID | None,
        qname: str | None,
        ctype: str,
        s_line: int,
        e_line: int,
    ) -> None:
        s = max(1, min(s_line, total_lines))
        e = max(s, min(e_line, total_lines))
        key = (s, e, ctype)
        if key in seen_spans:
            return
        chunk_text = "\n".join(lines[s - 1:e])
        if not chunk_text.strip():
            return
        seen_spans.add(key)
        drafts.append(
            _make_draft(
                source_file_id=source_file_id,
                symbol_id=sym_id,
                relative_path=relative_path,
                language=language,
                qualified_symbol_name=qname,
                chunk_type=ctype,
                start_line=s,
                end_line=e,
                content=chunk_text,
                chunking_config_version=chunking_config_version,
                embedding_model=embedding_model,
                embedding_model_version=embedding_model_version,
                embedding_dimension=embedding_dimension,
            )
        )

    # Prefer granular callable/component symbols first so we avoid duplicating whole classes + methods
    leaf_symbols = [
        s for s in symbols if s.symbol_type in ("method", "constructor", "function", "react_component")
    ]
    container_symbols = [
        s for s in symbols if s.symbol_type in ("class", "interface", "enum")
    ]

    covered_lines: set[int] = set()
    chosen = list(leaf_symbols)

    # Include container symbols only if they have no child leaf symbols inside them (e.g. DTOs/interfaces)
    for cont in container_symbols:
        has_child = any(
            ls.parent_symbol_id == cont.id or (cont.start_line <= ls.start_line <= cont.end_line and ls.end_line <= cont.end_line)
            for ls in leaf_symbols
        )
        if not has_child:
            chosen.append(cont)

    for sym in sorted(chosen, key=lambda x: (x.start_line, x.end_line)):
        if sym.symbol_type not in _PREFERRED_SYMBOL_TYPES:
            continue
        s0 = max(0, sym.start_line - 1)
        e0 = min(total_lines - 1, max(s0, sym.end_line - 1))
        span_text = "\n".join(lines[s0:e0 + 1])
        if estimate_tokens(span_text) <= max_tokens:
            _emit(sym.id, sym.qualified_name, sym.symbol_type, s0 + 1, e0 + 1)
        else:
            for ws, we in _split_line_window(lines, s0, e0, max_tokens, overlap_lines):
                _emit(sym.id, sym.qualified_name, f"{sym.symbol_type}_part", ws + 1, we + 1)
        covered_lines.update(range(s0 + 1, e0 + 2))

    # Fallback chunking for files without symbols (config, docs, manifests, scripts)
    if not drafts:
        ctype = "config" if language in ("JSON", "YAML", "XML", "Docker") else "file_block"
        for ws, we in _split_line_window(lines, 0, total_lines - 1, max_tokens, overlap_lines):
            _emit(None, None, ctype, ws + 1, we + 1)

    return drafts
