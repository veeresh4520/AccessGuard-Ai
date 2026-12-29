import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import PurePosixPath
from typing import Literal

import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser, Tree

SupportedGrammar = Literal["java", "javascript", "jsx", "typescript", "tsx"]

_EXT_TO_GRAMMAR: dict[str, SupportedGrammar] = {
    ".java": "java",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",
}

MAX_DIAGNOSTICS_PER_FILE = 25


@dataclass
class DiagnosticItem:
    diagnostic_type: str  # syntax_error | missing_token | parse_failure | skipped
    start_line: int       # 1-based
    end_line: int         # 1-based
    start_col: int        # 0-based
    message: str


@dataclass
class ParseResult:
    grammar: SupportedGrammar | None
    status: Literal["parsed", "parsed_with_errors", "unsupported", "skipped", "failed"]
    tree: Tree | None = None
    source_bytes: bytes = b""
    syntax_error_count: int = 0
    diagnostics: list[DiagnosticItem] = field(default_factory=list)
    duration_ms: float = 0.0


@lru_cache(maxsize=8)
def _get_language(grammar: SupportedGrammar) -> Language:
    if grammar == "java":
        return Language(tree_sitter_java.language())
    if grammar in ("javascript", "jsx"):
        return Language(tree_sitter_javascript.language())
    if grammar == "typescript":
        return Language(tree_sitter_typescript.language_typescript())
    if grammar == "tsx":
        return Language(tree_sitter_typescript.language_tsx())
    raise ValueError(f"Unsupported grammar: {grammar}")


def get_parser(grammar: SupportedGrammar) -> Parser:
    return Parser(_get_language(grammar))


def detect_grammar(relative_path: str) -> SupportedGrammar | None:
    ext = PurePosixPath(relative_path).suffix.lower()
    return _EXT_TO_GRAMMAR.get(ext)


def node_text(node: Node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def node_span(node: Node) -> dict[str, int]:
    """Convert Tree-sitter 0-based positions to AccessGuard conventions:
    - start_line / end_line: 1-based for display
    - start_col / end_col: 0-based byte columns
    - start_byte / end_byte: exact byte offsets in original snapshot file
    """
    return {
        "start_line": node.start_point[0] + 1,
        "end_line": node.end_point[0] + 1,
        "start_col": node.start_point[1],
        "end_col": node.end_point[1],
        "start_byte": node.start_byte,
        "end_byte": node.end_byte,
    }


def _collect_syntax_diagnostics(root: Node) -> tuple[int, list[DiagnosticItem]]:
    count = 0
    items: list[DiagnosticItem] = []

    stack = [root]
    while stack:
        curr = stack.pop()
        if curr.type == "ERROR" or curr.is_missing:
            count += 1
            if len(items) < MAX_DIAGNOSTICS_PER_FILE:
                kind = "missing_token" if curr.is_missing else "syntax_error"
                msg = (
                    f"Missing expected token near line {curr.start_point[0] + 1}"
                    if curr.is_missing
                    else f"Syntax error near line {curr.start_point[0] + 1}, col {curr.start_point[1]}"
                )
                items.append(
                    DiagnosticItem(
                        diagnostic_type=kind,
                        start_line=curr.start_point[0] + 1,
                        end_line=curr.end_point[0] + 1,
                        start_col=curr.start_point[1],
                        message=msg,
                    )
                )
            continue
        if curr.has_error:
            for child in reversed(curr.children):
                stack.append(child)

    return count, items


def parse_source_bytes(relative_path: str, source_bytes: bytes, *, max_file_bytes: int = 1_048_576) -> ParseResult:
    grammar = detect_grammar(relative_path)
    if grammar is None:
        return ParseResult(grammar=None, status="unsupported")

    if len(source_bytes) > max_file_bytes:
        return ParseResult(
            grammar=grammar,
            status="skipped",
            diagnostics=[
                DiagnosticItem(
                    diagnostic_type="skipped",
                    start_line=1,
                    end_line=1,
                    start_col=0,
                    message=f"File skipped: exceeds {max_file_bytes} byte parsing limit.",
                )
            ],
        )

    start = time.perf_counter()
    try:
        parser = get_parser(grammar)
        tree = parser.parse(source_bytes)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        if tree.root_node.has_error:
            err_count, diags = _collect_syntax_diagnostics(tree.root_node)
            return ParseResult(
                grammar=grammar,
                status="parsed_with_errors",
                tree=tree,
                source_bytes=source_bytes,
                syntax_error_count=err_count,
                diagnostics=diags,
                duration_ms=elapsed_ms,
            )

        return ParseResult(
            grammar=grammar,
            status="parsed",
            tree=tree,
            source_bytes=source_bytes,
            duration_ms=elapsed_ms,
        )
    except Exception:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return ParseResult(
            grammar=grammar,
            status="failed",
            duration_ms=elapsed_ms,
            diagnostics=[
                DiagnosticItem(
                    diagnostic_type="parse_failure",
                    start_line=1,
                    end_line=1,
                    start_col=0,
                    message="Parser failed unexpectedly on this file.",
                )
            ],
        )
