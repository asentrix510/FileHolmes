# ADR-0002: Size-Grouped Deduplication and Incremental Metadata Sync

- **Status:** Accepted
- **Date:** 2026-12-13
- **Milestone:** M2 (File Intelligence & Incremental Indexing)

## Context

Scanning and analyzing a personal filesystem repeatedly must avoid two expensive bottlenecks:
1. Reading and hashing every file on disk when most files have unique sizes.
2. Re-writing unchanged SQLite rows or clearing cached hashes on rescan.

## Decisions

### 1. Two-Phase Size-Grouped SHA-256 Deduplication

- **Phase 1 (Database only):** Query `files` for sizes with `COUNT(*) > 1` (excluding 0-byte files by default).
- **Phase 2 (Streaming I/O):** Hash only those candidate files lacking a cached `sha256` using 1 MiB chunked reads (`O(1)` memory), persist computed hashes back to SQLite, and group by `(size, sha256)`.
- **Why SHA-256 over MD5/CRC32:** Negligible speed difference on modern CPUs with hardware SHA extensions, while avoiding intentional/accidental collision risks.

### 2. Snapshot Diffing and Soft Deletes for Incremental Scans

- Before walking `roots`, load `{path: (size, modified_at, scan_status)}` scoped strictly to the target root prefixes.
- Unchanged files (`size`, `modified_at`, and `scan_status == 'indexed'` match) skip SQLite upserts completely.
- When a previously indexed file changes size or `modified_at`, the SQLite `ON CONFLICT` upsert resets `sha256 = NULL` so stale hashes are never reused.
- Missing files under non-errored folders are marked `scan_status = 'deleted'` rather than immediately deleted, preserving clean cleanup hooks for downstream document chunks and search indexes (Milestones 3–4).

### 3. Deterministic Analytics & Extension Classification

- File categories (`.pdf`, `.mp4`, `.py`, etc.), storage totals, recursive folder sizes (`WITH RECURSIVE`), and project markers (`pyproject.toml`, `package.json`, `.git`) run via deterministic lookup tables and SQL queries without LLM involvement.

## Alternatives Considered

1. **Hashing every file during initial scan** — Rejected because initial scan time would scale with total bytes on disk rather than file count.
2. **Pre-filtering with a 4 KB partial hash before full SHA-256** — Deferred; adds code complexity and can be layered in later if profiling shows large same-size non-duplicate media files (e.g., fixed-size disk images).
3. **Hard-deleting missing files during scan** — Rejected until downstream document/FTS/vector cleanup exists, as soft status (`'deleted'`) makes cascade cleanup explicit and auditable.

## Consequences

- **Positive:** Unique-size files require zero disk reads during duplicate checks; unchanged rescans perform zero file upserts; locked folders (`PermissionError`) do not trigger false deletions.
- **Negative / Trade-offs:** Timestamp-based incremental detection assumes normal edits update `modified_at` or `size` (true for standard editors; a rare fixed-size in-place edit preserving mtime would require a forced rehash).
- **Verification:** Covered by `tests/test_duplicates.py`, `tests/test_incremental_scan.py`, and `tests/test_analytics_and_projects.py`.
