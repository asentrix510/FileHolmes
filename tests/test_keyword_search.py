"""Unit and integration tests for FTS5 keyword search, escaping, filters, and pagination."""

from __future__ import annotations

from pathlib import Path

import pytest

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.extract import ingest_documents
from fileholmes.scanner import scan_and_index
from fileholmes.search import SearchFilters, build_fts_query, search_keyword, sync_fts_index


def test_build_fts_query_escapes_special_operators_safely() -> None:
    assert build_fts_query("   ") is None
    assert build_fts_query("!!!---:::") is None
    assert build_fts_query("C++ CPU-scheduling: OR (test)") == '"C" "CPU" "scheduling" "OR" "test"*'
    assert build_fts_query("os", prefix_last=True) == '"os"*'


def test_search_keyword_ranks_combines_and_filters_with_pagination(tmp_path: Path) -> None:
    workspace = tmp_path / "files"
    school = workspace / "school"
    work = workspace / "work"
    school.mkdir(parents=True)
    work.mkdir(parents=True)

    os_notes = school / "os_notes.txt"
    os_notes.write_text(
        "CPU scheduling algorithms include round robin and shortest job first.\n\n"
        + ("Extra filler paragraph.\n\n" * 10),
        encoding="utf-8",
    )

    scheduling_py = work / "cpu_scheduler.py"
    scheduling_py.write_text("def schedule_cpu():\n    return 'fifo'\n", encoding="utf-8")

    photo = school / "cpu_diagram.png"
    photo.write_bytes(b"\x89PNG" * 20)

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)

    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))
        ingest_documents(conn, max_chars=120, overlap_chars=20)
        sync_fts_index(conn)

        # 1. Text + prefix search finds content and filename matches without duplicates per file.
        res = search_keyword(conn, "schedul")
        assert res.total_count == 2
        paths = [h.path.name for h in res.hits]
        assert set(paths) == {"os_notes.txt", "cpu_scheduler.py"}
        os_hit = next(h for h in res.hits if h.name == "os_notes.txt")
        assert os_hit.snippet is not None
        assert "[" in os_hit.snippet

        # 2. Special punctuation and unbalanced operators never raise OperationalError.
        special = search_keyword(conn, "CPU-scheduling: (algorithms)")
        assert special.total_count == 1
        assert special.hits[0].name == "os_notes.txt"

        malformed = search_keyword(conn, 'C++: "unclosed OR (AND')
        assert malformed.total_count == 0

        # 3. Filters: category='image' matches only cpu_diagram.png for 'cpu'.
        img_res = search_keyword(conn, "cpu", filters=SearchFilters(category="image"))
        assert img_res.total_count == 1
        assert img_res.hits[0].name == "cpu_diagram.png"
        assert img_res.hits[0].matched_in == "filename"

        # 4. Directory filter + pagination.
        page1 = search_keyword(
            conn, "cpu", filters=SearchFilters(directory=school), limit=1, offset=0
        )
        page2 = search_keyword(
            conn, "cpu", filters=SearchFilters(directory=school), limit=1, offset=1
        )
        assert page1.total_count == 2
        assert len(page1.hits) == 1
        assert len(page2.hits) == 1
        assert page1.hits[0].file_id != page2.hits[0].file_id

        # 5. Empty query with active filter browses matching files.
        browse = search_keyword(conn, "", filters=SearchFilters(extension=".py"))
        assert browse.total_count == 1
        assert browse.hits[0].name == "cpu_scheduler.py"

        with pytest.raises(ValueError):
            search_keyword(conn, "cpu", limit=0)
    finally:
        conn.close()
