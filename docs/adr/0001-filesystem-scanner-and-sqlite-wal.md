# ADR-0001: Filesystem Traversal Strategy and SQLite WAL Persistence

- **Status:** Accepted
- **Date:** 2026-12-13
- **Milestone:** M1 (Filesystem Scanner)

## Context

FileHolmes needs to scan tens or hundreds of thousands of files across Windows drives without:
- Hitting Python's recursion limit (`RecursionError` at depth ~1000).
- Entering infinite cycles through symbolic links or Windows directory junctions.
- Crashing on `PermissionError`, `FileNotFoundError` (TOCTOU races), or long paths.
- Suffering slow per-file `stat` syscalls or slow per-row SQLite commits.

## Decisions

### 1. Iterative `os.scandir()` Stack Traversal (Generator Pipeline)

We will build an **explicit stack-based iterative directory walker** powered by `os.scandir()`, yielding discovered entries as a Python generator (`Iterator[ScanEvent]`), rather than calling `Path.rglob("*")` or `os.walk()`.

Why `os.scandir()`?
- On Windows (`FindFirstFileW` / `FindNextFileW`), `os.scandir()` returns `DirEntry` objects whose `.is_dir()`, `.is_file()`, `.is_symlink()`, and `.stat(follow_symlinks=False)` often reuse attributes already fetched by the OS directory enumeration call—avoiding an extra `stat()` syscall per file.
- An explicit stack (`list[Path]`) avoids `RecursionError` on deeply nested directories and lets us **prune excluded directories before descending** into them.
- A generator yields results incrementally with $O(\text{depth})$ memory instead of building a giant `list` of all paths in RAM.

### 2. Symlink & Junction Cycle Protection

- By default (`follow_symlinks=False`), we **never descend** into directory symlinks or Windows junctions/reparse points (`entry.is_symlink()` or `entry.is_junction()` in Python 3.12+ / `FILE_ATTRIBUTE_REPARSE_POINT`).
- If `follow_symlinks=True` is ever enabled, we track visited `(st_dev, st_ino)` pairs so cycles are broken in $O(1)$.

### 3. SQLite in WAL Mode with Batched Transactions

- We will enable `PRAGMA journal_mode=WAL;`, `PRAGMA synchronous=NORMAL;`, and `PRAGMA foreign_keys=ON;`.
- WAL (Write-Ahead Logging) allows concurrent readers (FastAPI dashboard/search) while a background scan transaction writes.
- File and folder upserts will be committed in **batches** (default `500` rows per transaction) rather than one `COMMIT` per file, turning thousands of disk fsyncs into a handful of fast transactions.

## Alternatives Considered

1. **`pathlib.Path.rglob("*")`** — Concise, but offers poor control over pruning excluded subtrees before descending and swallows/aborts differently on permission errors.
2. **`os.walk()`** — Supports pruning (`dirs[:] = ...`), and in modern Python uses `os.scandir()` internally, but does not directly expose `DirEntry.stat()` without extra path joining + `os.lstat()` calls.
3. **PostgreSQL / DuckDB** — Overkill for a local-first single-user Windows app; SQLite ships with Python, requires zero daemon setup, and includes FTS5 for Milestone 4.

## Consequences

- **Positive:** Fast Windows enumeration, $O(\text{depth})$ traversal memory, safe error isolation, high SQLite write throughput, concurrent read+write access.
- **Negative / Trade-offs:** `os.scandir` handles must be closed cleanly (`with os.scandir(...) as it:`), and Windows `st_ctime` vs `st_birthtime` quirks require explicit handling in the metadata extractor.
- **Verification:** Unit tests for symlinks/permissions/exclusions + integration benchmark measuring files/second into SQLite.
