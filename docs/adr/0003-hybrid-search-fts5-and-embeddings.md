# ADR-0003: Hybrid Search via SQLite FTS5, Local Embeddings, and RRF

- **Status:** Accepted
- **Date:** 2026-12-16
- **Milestone:** M4 (Hybrid Search Engine)

## Context

FileHolmes needs fast, offline search across both exact identifiers (filenames, extensions, function names, error codes) and conceptual natural-language queries ("notes about how the OS picks which program runs next"). Neither pure keyword search nor pure semantic search handles both workloads well.

## Decisions

### 1. Dual SQLite FTS5 Tables + Query Sanitization

- Maintain `files_fts` (`name`, `extension`, `path`, `category`) so non-text files (images, binaries, scanned PDFs) remain searchable by metadata, alongside `chunks_fts` (`content`) for document body retrieval and highlighted snippets.
- Use `tokenize='unicode61 remove_diacritics 2'` for Unicode/accent normalization (`résumé` ↔ `resume`).
- Sanitize raw queries into quoted word tokens (`build_fts_query`) so punctuation like `C++`, `-`, `:`, or unbalanced quotes never cause `fts5: syntax error`.
- Deduplicate chunk matches per `file_id` via a two-step CTE (`chunk_raw` → `ROW_NUMBER() OVER (PARTITION BY file_id ...)`), honoring SQLite's restriction against `bm25()` inside window clauses.

### 2. Local Float32 Vector Storage Inside SQLite

- Use Sentence Transformers (`all-MiniLM-L6-v2`, lazy-loaded behind an `EmbeddingProvider` protocol) to embed document chunks into L2-normalized 384-d `float32` vectors.
- Persist vectors in `chunk_embeddings` (`BLOB` + `ON DELETE CASCADE` on `document_chunks.id`) so deletes and incremental edits clean up automatically without an external vector database server.
- Compute cosine similarity via a single vectorized NumPy dot product (`matrix @ query_vec`), filtering metadata in SQL first.

### 3. Reciprocal Rank Fusion (RRF) + Offline Evaluation

- Combine keyword and semantic rankings via `score = w_kw / (60 + rank_kw) + w_sem / (60 + rank_sem)` so unbounded BM25 scores and bounded cosine similarities fuse without fragile score calibration.
- Verify retrieval quality with an offline evaluation harness (`Precision@K`, `Recall@K`, `MRR`).

## Alternatives Considered

1. **External vector database (Chroma / Qdrant / FAISS)** — Deferred; adds operational overhead and cross-store sync complexity, whereas SQLite BLOB + NumPy handles tens of thousands of personal chunks in milliseconds inside one file.
2. **Weighted linear sum of raw BM25 + cosine scores** — Rejected because BM25 magnitudes vary widely by query and corpus size, requiring brittle min-max normalization.
3. **Pure semantic search without FTS5** — Rejected because exact identifiers, filenames, and metadata queries degrade without lexical matching.

## Consequences

- **Positive:** Single-file storage, zero external search daemons, deterministic keyword fallback when embedding models are skipped, measurable ranking evaluation.
- **Negative / Trade-offs:** Linear NumPy scan over stored vectors scales up to ~100k chunks comfortably; larger corpora would later swap the vector lookup behind `search_semantic()` for `sqlite-vec` or an ANN index.
- **Verification:** Covered by `tests/test_fts_sync.py`, `tests/test_keyword_search.py`, `tests/test_embeddings.py`, `tests/test_hybrid_search.py`, and `tests/test_search_eval.py`.
