# Repository Intelligence Engine — Phase 3 (`docs/REPOSITORY_INTELLIGENCE.md`)

## Architecture
```text
Immutable Snapshot (/data/storage/snapshots/{snapshot_id}/)
  -> POST /api/v1/snapshots/{id}/intelligence (202 Accepted)
  -> Persists IntelligenceJob (queued) in PostgreSQL + dispatches Celery task via Redis
  -> Celery worker atomically claims job (UPDATE ... WHERE status='queued')
  -> Loads eligible non-excluded, non-binary, non-sensitive files (< 1 MB)
  -> Tree-sitter parses original source bytes (Java, JS, JSX, TS, TSX)
  -> Language adapters extract symbols, imports, calls, inheritance, DI, JSX usages & endpoints
  -> Pass 2 resolves cross-file imports, conservative calls, same-file Express handlers & graph edges
  -> Persists ParsedFileRecord, CodeSymbol, CodeRelationship, ApiEndpoint, ParsingDiagnostic
  -> NetworkX MultiDiGraph supports bounded BFS, shortest path, cycle detection, SCC & impact
```

## Supported Languages & Frameworks
- **Grammars (`tree-sitter==0.24.0`):** Java (`0.23.5`), JavaScript/JSX (`0.23.1`), TypeScript/TSX (`0.23.2`).
- **Frameworks:** Spring Boot (`@RestController`/`@Controller`, `@RequestMapping` + method mapping combining, constructor/`@Autowired` DI), Express.js (`app/router.get/post/put/delete/patch/use` + same-file handler linking), React (components + JSX usage), Next.js App Router (`route.ts`/`route.js` function and arrow-function HTTP exports).
- **Source Location Conventions:** 1-based `start_line`/`end_line` for display, 0-based `start_col`/`end_col` byte columns, exact `start_byte`/`end_byte` offsets. (Tree-sitter `class_declaration` spans include attached Java annotations.)

## Why Tree-sitter Over Regex?
Regex breaks on nested braces, comments, strings, CRLF/Unicode, and multiline declarations. Tree-sitter builds a real **concrete syntax tree (CST)** with error recovery (`parsed_with_errors`), allowing AccessGuard to normalize an AST-like symbol and relationship index without executing user code.

## Deterministic Internal Tools (`backend/app/intelligence/tools.py`)
Foundation for Phase 4 Hybrid RAG and Phase 5 Multi-Agent Engine: `list_repository_files`, `get_source_range`, `find_symbol`, `get_file_symbols`, `get_file_dependencies`, `list_api_endpoints`, `get_impact_candidates`, `get_dependency_path`, `search_source_text`.

## Honest Limitations
- Static analysis cannot guarantee runtime dispatch accuracy (dynamic calls, reflection, or ambiguous overloaded names are marked `ambiguous` or `unresolved`).
- Parsing diagnostics are syntax recovery notices—not compiler errors or vulnerability severity scores.
- Incremental per-file reuse across snapshots is not enabled yet (each intelligence run cleanly re-indexes the snapshot for correctness).
