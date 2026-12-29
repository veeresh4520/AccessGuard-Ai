from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from tree_sitter import Tree


@dataclass
class ExtractedSymbol:
    local_key: str
    name: str
    qualified_name: str
    symbol_type: str  # class|interface|enum|method|function|constructor|field|variable|react_component
    parent_local_key: str | None = None
    visibility: str | None = None
    modifiers: list[str] = field(default_factory=list)
    parameters: list[dict] = field(default_factory=list)
    return_type: str | None = None
    signature: str | None = None
    doc_summary: str | None = None
    annotations: list[str] = field(default_factory=list)
    start_line: int = 1
    end_line: int = 1
    start_col: int = 0
    end_col: int = 0
    start_byte: int = 0
    end_byte: int = 0


@dataclass
class ExtractedImport:
    raw_target: str
    imported_names: list[str] = field(default_factory=list)
    is_wildcard: bool = False
    is_static: bool = False
    start_line: int = 1
    end_line: int = 1


@dataclass
class ExtractedCall:
    caller_local_key: str | None
    called_name: str
    receiver: str | None
    arg_count: int
    start_line: int
    end_line: int


@dataclass
class ExtractedInheritance:
    source_local_key: str
    target_name: str
    relationship_type: str  # EXTENDS | IMPLEMENTS
    start_line: int
    end_line: int


@dataclass
class ExtractedEndpoint:
    http_method: str
    route_pattern: str
    framework: str
    handler_local_key: str | None
    handler_name: str | None
    controller_name: str | None
    middleware_refs: list[str] = field(default_factory=list)
    start_line: int = 1
    end_line: int = 1
    resolution_status: str = "complete"
    evidence: str = ""


@dataclass
class ExtractedJsxUsage:
    parent_local_key: str | None
    component_name: str
    start_line: int
    end_line: int


@dataclass
class FileExtractionResult:
    package_name: str | None = None
    symbols: list[ExtractedSymbol] = field(default_factory=list)
    imports: list[ExtractedImport] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)
    calls: list[ExtractedCall] = field(default_factory=list)
    inheritances: list[ExtractedInheritance] = field(default_factory=list)
    endpoints: list[ExtractedEndpoint] = field(default_factory=list)
    jsx_usages: list[ExtractedJsxUsage] = field(default_factory=list)
    injections: list[tuple[str, str, int]] = field(default_factory=list)  # (class_key, dep_type, line)


class LanguageAdapter(ABC):
    @abstractmethod
    def extract(self, relative_path: str, tree: Tree, source_bytes: bytes) -> FileExtractionResult: ...
