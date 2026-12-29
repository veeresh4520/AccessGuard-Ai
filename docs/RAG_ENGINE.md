# Codebase RAG & Knowledge Retrieval Engine (Phase 4)

AccessGuard AI's Phase 4 knowledge engine turns immutable repository snapshots and Phase 3 Tree-sitter/NetworkX intelligence into **citation-backed, token-budgeted code context** for future AI agents. It does **not** run LLM agents, detect bugs, generate patches, or execute uploaded repository code.

## Pipeline Overview

```
Repository Snapshot (Phase 2)
  -> Repository Intelligence: symbols + call/dependency graph (Phase 3)
  -> Structure-Aware Chunking (chunker.py)
  -> Incremental Embedding Generation (embeddings.py, project-scoped reuse)
  -> PostgreSQL + pgvector storage & FTS index (0004_rag_pgvector)
  -> Hybrid Retrieval: pgvector cosine <=> + Postgres FTS + RRF (search.py)
  -> Bounded NetworkX Graph Expansion (context_assembler.py)
  -> Deduplicated, Token-Budgeted Context Assembly
```

## Components

- **Structure-Aware Chunker** (`backend/app/retrieval/chunker.py`):
  - Uses Phase 3 `CodeSymbol` spans (classes, interfaces, methods, functions, React components, API handlers) before falling back to line-window slicing with configurable overlap (`CHUNK_MAX_TOKENS`, `CHUNK_OVERLAP_LINES`).
  - Splits identifiers on camelCase, PascalCase, and `snake_case` (`split_identifiers`) for better keyword recall.
  - Keeps **original source content** (`content`) separate from enriched `embedding_text`.
  - Computes two SHA-256 hashes:
    - `content_hash`: exact chunk source text.
    - `embedding_input_hash`: enriched embedding text + embedding model + version + dimension + chunking config version.
- **Embedding Provider Abstraction** (`backend/app/retrieval/embeddings.py`):
  - Abstract `EmbeddingProvider` interface (`embed_documents`, `embed_query`, `health_check`).
  - **Default offline provider (`local_hash` / `LocalHashEmbeddingProvider`):** 384-dimensional L2-normalized feature-hashing dense vectors. Runs completely offline with zero GPU/PyTorch weight downloads and never sends private source code externally.
    - *Important limitation:* `local_hash` is a deterministic lexical/subword dense vector provider, **not** a neural transformer embedding model. It handles exact/subword overlap well, but cannot capture deep semantic synonyms the way neural models do.
  - **Optional external provider (`openai_compatible` / `OpenAICompatibleEmbeddingProvider`):** Supports OpenAI, Azure/compatible proxies, or local Ollama `/v1/embeddings` endpoints.
    - Explicitly gated by `ALLOW_EXTERNAL_EMBEDDINGS=true` — refuses to transmit repository code externally unless opted in.
    - Validates response count (`len(vectors) == len(inputs)`), vector dimensions, timeouts, and retries on transient `429`/5xx errors.
- **PostgreSQL + pgvector Storage** (`backend/app/models/knowledge.py`, `backend/migrations/versions/0004_rag_pgvector.py`):
  - Enables `CREATE EXTENSION IF NOT EXISTS vector` (tested against `pgvector 0.8.7` in `pgvector/pgvector:pg16`).
  - Tables: `knowledge_index_versions`, `knowledge_indexing_jobs`, `code_chunks`, `chunk_embeddings`.
  - Uses exact cosine distance (`embedding <=> :qvec`) filtered by `snapshot_id`, `embedding_model`, `embedding_model_version`, and `embedding_dimension`.
  - *Why exact search instead of HNSW?* For single-repository snapshot sizes typical of development and small-to-medium codebases, exact scan gives 100% recall with millisecond latency and zero HNSW memory/index-build overhead or post-filter recall degradation. HNSW can be evaluated later if individual snapshots scale to hundreds of thousands of chunks.
  - Full-text search uses PostgreSQL `to_tsvector('simple', ...)` with a GIN index (`ix_code_chunks_fts`) plus escaped `LIKE ... ESCAPE '\'` identifier matching.
- **Incremental Background Indexing** (`backend/app/workers/knowledge_tasks.py`):
  - Celery task claimed atomically (`UPDATE ... WHERE status='queued'`).
  - Reuses existing `ChunkEmbedding` rows **within the same `project_id`** when `embedding_input_hash`, `embedding_model`, `embedding_model_version`, and `embedding_dimension` all match. Never reuses embeddings across users or projects.
  - Builds and embeds new chunks **before** swapping; deletes old chunks/embeddings for that snapshot only in the final atomic transaction after checking cancellation.
  - Active-job guard returns `409 Conflict` when a job is already `queued`, `running`, or `cancellation_requested`.
- **Hybrid Retrieval & RRF** (`backend/app/retrieval/search.py`):
  - Combines independent semantic (`pgvector <=>`) and keyword (Postgres FTS + escaped `LIKE`) rankings using **Reciprocal Rank Fusion**:
    $$\text{RRF}(d) = \sum_{r \in \text{rankings}} \frac{1}{k + \text{rank}_r(d)}$$
    with configurable `RAG_RRF_K` (default `60`).
  - Validates query vector values are finite (`math.isfinite`) before formatting the `pgvector` literal.
  - Retrieval scores represent ranking relevance — **not** probabilities that a bug exists.
- **Graph-Enhanced Context Assembly** (`backend/app/retrieval/context_assembler.py`):
  - Optional bounded BFS over the Phase 3 NetworkX graph to pull in related callers, callees, controllers, services, and imports.
  - Deduplicates overlapping chunks, enforces `token_budget`, tracks `truncated`, and returns `insufficient_context: true` when no relevant evidence exists.

## Configuration Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `EMBEDDING_PROVIDER` | `local_hash` | `local_hash` or `openai_compatible` |
| `EMBEDDING_MODEL` | `local-hash-code-v1` | Model identifier stored with every vector |
| `EMBEDDING_MODEL_VERSION` | `1` | Version string checked on reuse & search |
| `EMBEDDING_DIMENSION` | `384` | Vector dimensionality (must match provider output) |
| `ALLOW_EXTERNAL_EMBEDDINGS` | `false` | Must be `true` to transmit code to an external API |
| `EMBEDDING_API_BASE` | `""` | Base URL for `openai_compatible` provider |
| `EMBEDDING_API_KEY` | `""` | API key (never hardcoded or logged) |
| `EMBEDDING_TIMEOUT_SECONDS` | `30` | Request timeout for external embeddings |
| `EMBEDDING_BATCH_SIZE` | `32` | Batch size per embedding call |
| `CHUNK_MAX_TOKENS` | `450` | Max estimated tokens per chunk |
| `CHUNK_OVERLAP_LINES` | `6` | Overlap lines for fallback window chunking |
| `CHUNKING_CONFIG_VERSION` | `1` | Invalidates cached embeddings when chunking rules change |
| `RAG_RRF_K` | `60` | Reciprocal Rank Fusion smoothing constant |
| `RAG_DEFAULT_TOKEN_BUDGET` | `3500` | Default context assembly token budget |

## Security & Privacy Notes

- All knowledge endpoints enforce authentication and project/snapshot ownership (`403` for cross-user access).
- Embedding reuse is strictly scoped to `project_id`; no global cross-tenant vector cache exists.
- Source code and documentation inside repositories are treated as untrusted data (never executed; never allowed to override system instructions).
- External embedding providers are blocked by default until `ALLOW_EXTERNAL_EMBEDDINGS=true` is explicitly configured.
- Secret detection relies on Phase 2 heuristics; it cannot guarantee detection of every possible credential format.
