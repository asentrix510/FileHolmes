"""SQLite connection management and schema initialization."""

from __future__ import annotations

import sqlite3
from pathlib import Path

_CORE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    parent_id INTEGER REFERENCES folders(id) ON DELETE CASCADE,
    has_git INTEGER NOT NULL DEFAULT 0,
    last_scanned_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id INTEGER REFERENCES folders(id) ON DELETE SET NULL,
    path TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    extension TEXT NOT NULL,
    size INTEGER NOT NULL,
    mime_type TEXT,
    category TEXT,
    created_at TEXT,
    modified_at TEXT NOT NULL,
    sha256 TEXT,
    indexed_at TEXT NOT NULL,
    scan_status TEXT NOT NULL DEFAULT 'indexed'
);

CREATE INDEX IF NOT EXISTS idx_folders_parent_id ON folders(parent_id);
CREATE INDEX IF NOT EXISTS idx_files_folder_id ON files(folder_id);
CREATE INDEX IF NOT EXISTS idx_files_size ON files(size);
CREATE INDEX IF NOT EXISTS idx_files_extension ON files(extension);
CREATE INDEX IF NOT EXISTS idx_files_scan_status ON files(scan_status);
CREATE INDEX IF NOT EXISTS idx_files_status_size ON files(scan_status, size DESC);
CREATE INDEX IF NOT EXISTS idx_files_status_mtime ON files(scan_status, modified_at ASC);
CREATE INDEX IF NOT EXISTS idx_files_status_cat ON files(scan_status, category, size);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id INTEGER NOT NULL UNIQUE REFERENCES files(id) ON DELETE CASCADE,
    extracted_text TEXT,
    extraction_status TEXT NOT NULL,
    error_message TEXT,
    source_modified_at TEXT NOT NULL,
    extracted_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    UNIQUE(document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(extraction_status);
CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON document_chunks(document_id);

CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(
    name,
    extension,
    path,
    category,
    indexed_at UNINDEXED,
    tokenize='unicode61 remove_diacritics 2'
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    file_id UNINDEXED,
    content,
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS chunk_embeddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chunk_id INTEGER NOT NULL REFERENCES document_chunks(id) ON DELETE CASCADE,
    model_name TEXT NOT NULL,
    dimension INTEGER NOT NULL,
    vector BLOB NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(chunk_id, model_name)
);

CREATE INDEX IF NOT EXISTS idx_embeddings_model_chunk ON chunk_embeddings(model_name, chunk_id);

CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recommendation_type TEXT NOT NULL,
    target_path TEXT NOT NULL,
    description TEXT NOT NULL,
    reason TEXT NOT NULL,
    confidence REAL NOT NULL,
    risks TEXT NOT NULL,
    affected_paths_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS operation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operation_type TEXT NOT NULL,
    source_path TEXT NOT NULL,
    destination_path TEXT,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    undone_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_recommendations_status ON recommendations(status);
CREATE INDEX IF NOT EXISTS idx_operation_history_status ON operation_history(status);
"""


def connect_db(db_path: Path, *, check_same_thread: bool = False) -> sqlite3.Connection:
    """Open a SQLite connection configured with busy timeout and foreign keys.

    `check_same_thread=False` allows FastAPI's AnyIO threadpool to open, execute,
    and close a per-request connection across different worker threads safely.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=60.0, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=60000;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def initialize_schema(conn: sqlite3.Connection) -> None:
    """Enable WAL mode and create/migrate core index tables and indexes."""
    conn.execute("PRAGMA journal_mode=WAL;")
    with conn:
        conn.executescript(_CORE_SCHEMA_SQL)
        cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(folders)").fetchall()}
        if "has_git" not in cols:
            conn.execute("ALTER TABLE folders ADD COLUMN has_git INTEGER NOT NULL DEFAULT 0")
