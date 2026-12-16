"""Explorer, analytics, duplicate-finder, and project-discovery routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from fileholmes.api.deps import DbDep
from fileholmes.api.schemas import (
    AnalyticsResponse,
    CategoryStatResponse,
    DuplicateFileResponse,
    DuplicateGroupResponse,
    DuplicatesResponse,
    ExtensionStatResponse,
    FileDetailResponse,
    FileGroupResponse,
    FileGroupsResponse,
    FileItemResponse,
    FileListResponse,
    FileStatResponse,
    FolderItemResponse,
    FolderStatResponse,
    GroupedFileResponse,
    ProjectResponse,
)
from fileholmes.intel import (
    GroupType,
    build_file_groups,
    detect_projects,
    find_duplicates,
    get_storage_summary,
)

router = APIRouter(prefix="/api", tags=["explorer & intelligence"])


@router.get("/folders", response_model=list[FolderItemResponse])
def list_folders(
    conn: DbDep,
    parent_id: int | None = Query(default=None),
) -> list[FolderItemResponse]:
    if parent_id is None:
        rows = conn.execute(
            """
            SELECT fo.id, fo.path, fo.name, fo.parent_id, fo.last_scanned_at,
                   COUNT(f.id) AS direct_file_count
            FROM folders fo
            LEFT JOIN files f ON f.folder_id = fo.id AND f.scan_status = 'indexed'
            WHERE fo.parent_id IS NULL
            GROUP BY fo.id
            ORDER BY fo.path ASC
            """
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT fo.id, fo.path, fo.name, fo.parent_id, fo.last_scanned_at,
                   COUNT(f.id) AS direct_file_count
            FROM folders fo
            LEFT JOIN files f ON f.folder_id = fo.id AND f.scan_status = 'indexed'
            WHERE fo.parent_id = ?
            GROUP BY fo.id
            ORDER BY fo.name ASC
            """,
            (parent_id,),
        ).fetchall()

    return [
        FolderItemResponse(
            id=int(r["id"]),
            path=str(r["path"]),
            name=str(r["name"]),
            parent_id=int(r["parent_id"]) if r["parent_id"] is not None else None,
            last_scanned_at=str(r["last_scanned_at"]),
            direct_file_count=int(r["direct_file_count"]),
        )
        for r in rows
    ]


@router.get("/files", response_model=FileListResponse)
def list_files(
    conn: DbDep,
    folder_id: int | None = Query(default=None),
    category: str | None = Query(default=None),
    extension: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> FileListResponse:
    clauses = ["scan_status = 'indexed'"]
    params: list[object] = []

    if folder_id is not None:
        clauses.append("folder_id = ?")
        params.append(folder_id)
    if category:
        clauses.append("LOWER(COALESCE(category, 'other')) = ?")
        params.append(category.strip().lower())
    if extension:
        ext = extension.strip().lower()
        if not ext.startswith("."):
            ext = f".{ext}"
        clauses.append("extension = ?")
        params.append(ext)

    where_sql = " AND ".join(clauses)
    total_count = int(
        conn.execute(f"SELECT COUNT(*) AS cnt FROM files WHERE {where_sql}", params).fetchone()[
            "cnt"
        ]
    )
    rows = conn.execute(
        f"""
        SELECT id, folder_id, path, name, extension, size, mime_type,
               COALESCE(category, 'other') AS category, created_at, modified_at
        FROM files
        WHERE {where_sql}
        ORDER BY name ASC, path ASC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    return FileListResponse(
        items=[
            FileItemResponse(
                id=int(r["id"]),
                folder_id=int(r["folder_id"]) if r["folder_id"] is not None else None,
                path=str(r["path"]),
                name=str(r["name"]),
                extension=str(r["extension"]),
                size_bytes=int(r["size"]),
                mime_type=str(r["mime_type"]) if r["mime_type"] is not None else None,
                category=str(r["category"]),
                created_at=str(r["created_at"]) if r["created_at"] is not None else None,
                modified_at=str(r["modified_at"]),
            )
            for r in rows
        ],
        total_count=total_count,
        limit=limit,
        offset=offset,
    )


@router.get("/files/{file_id}", response_model=FileDetailResponse)
def get_file_detail(file_id: int, conn: DbDep) -> FileDetailResponse:
    row = conn.execute(
        """
        SELECT f.id, f.folder_id, f.path, f.name, f.extension, f.size, f.mime_type,
               COALESCE(f.category, 'other') AS category, f.created_at, f.modified_at,
               f.sha256, d.extraction_status, d.extracted_text,
               (SELECT COUNT(*) FROM document_chunks dc WHERE dc.document_id = d.id) AS chunk_count
        FROM files f
        LEFT JOIN documents d ON d.file_id = f.id
        WHERE f.id = ? AND f.scan_status = 'indexed'
        """,
        (file_id,),
    ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    raw_text: str | None = row["extracted_text"]
    preview = raw_text[:2000] if raw_text else None
    return FileDetailResponse(
        id=int(row["id"]),
        folder_id=int(row["folder_id"]) if row["folder_id"] is not None else None,
        path=str(row["path"]),
        name=str(row["name"]),
        extension=str(row["extension"]),
        size_bytes=int(row["size"]),
        mime_type=str(row["mime_type"]) if row["mime_type"] is not None else None,
        category=str(row["category"]),
        created_at=str(row["created_at"]) if row["created_at"] is not None else None,
        modified_at=str(row["modified_at"]),
        sha256=str(row["sha256"]) if row["sha256"] is not None else None,
        extraction_status=(
            str(row["extraction_status"]) if row["extraction_status"] is not None else None
        ),
        chunk_count=int(row["chunk_count"] or 0),
        text_preview=preview,
    )


@router.get("/analytics", response_model=AnalyticsResponse)
def get_analytics(
    conn: DbDep,
    top_n: int = Query(default=10, ge=1, le=50),
) -> AnalyticsResponse:
    summary = get_storage_summary(conn, top_n=top_n)
    return AnalyticsResponse(
        total_files=summary.total_files,
        total_folders=summary.total_folders,
        total_bytes=summary.total_bytes,
        cached_duplicate_wasted_bytes=summary.cached_duplicate_wasted_bytes,
        by_category=[
            CategoryStatResponse(
                category=c.category,
                file_count=c.file_count,
                total_bytes=c.total_bytes,
            )
            for c in summary.by_category
        ],
        top_extensions=[
            ExtensionStatResponse(
                extension=e.extension,
                file_count=e.file_count,
                total_bytes=e.total_bytes,
            )
            for e in summary.top_extensions
        ],
        largest_files=[
            FileStatResponse(
                file_id=f.file_id,
                path=f.path,
                name=f.name,
                category=f.category,
                size_bytes=f.size_bytes,
                modified_at=f.modified_at,
            )
            for f in summary.largest_files
        ],
        oldest_files=[
            FileStatResponse(
                file_id=f.file_id,
                path=f.path,
                name=f.name,
                category=f.category,
                size_bytes=f.size_bytes,
                modified_at=f.modified_at,
            )
            for f in summary.oldest_files
        ],
        largest_folders=[
            FolderStatResponse(
                folder_id=fo.folder_id,
                path=fo.path,
                name=fo.name,
                direct_file_count=fo.direct_file_count,
                direct_bytes=fo.direct_bytes,
                subtree_bytes=fo.subtree_bytes,
            )
            for fo in summary.largest_folders
        ],
    )


@router.get("/projects", response_model=list[ProjectResponse])
def list_projects(conn: DbDep) -> list[ProjectResponse]:
    return [
        ProjectResponse(
            root_path=str(p.root_path),
            name=p.name,
            project_type=p.project_type,
            markers=list(p.markers),
            has_git=p.has_git,
        )
        for p in detect_projects(conn)
    ]


@router.get("/duplicates", response_model=DuplicatesResponse)
def list_duplicates(
    conn: DbDep,
    include_empty: bool = Query(default=False),
) -> DuplicatesResponse:
    groups = find_duplicates(conn, include_empty=include_empty)
    total_wasted = sum(g.wasted_bytes for g in groups)
    return DuplicatesResponse(
        groups=[
            DuplicateGroupResponse(
                sha256=g.sha256,
                size_bytes=g.size_bytes,
                wasted_bytes=g.wasted_bytes,
                files=[
                    DuplicateFileResponse(
                        file_id=f.file_id,
                        path=str(f.path),
                        name=f.name,
                        modified_at=f.modified_at,
                    )
                    for f in g.files
                ],
            )
            for g in groups
        ],
        total_groups=len(groups),
        total_wasted_bytes=total_wasted,
    )


@router.get("/groups", response_model=FileGroupsResponse)
def list_file_groups(
    conn: DbDep,
    path_filter: str | None = Query(default=None),
    group_type: Annotated[GroupType | None, Query()] = None,
    limit: int = Query(default=60, ge=1, le=200),
) -> FileGroupsResponse:
    """Group related files by topic similarity and cluttered folder categories."""
    summary = build_file_groups(
        conn,
        path_filter=path_filter,
        group_type=group_type,
        limit=limit,
    )
    return FileGroupsResponse(
        groups=[
            FileGroupResponse(
                group_id=g.group_id,
                group_type=g.group_type,
                title=g.title,
                reason=g.reason,
                suggested_folder=g.suggested_folder,
                total_bytes=g.total_bytes,
                file_count=g.file_count,
                files=[
                    GroupedFileResponse(
                        file_id=f.file_id,
                        path=f.path,
                        name=f.name,
                        category=f.category,
                        size_bytes=f.size_bytes,
                        modified_at=f.modified_at,
                    )
                    for f in g.files
                ],
            )
            for g in summary.groups
        ],
        total_groups=summary.total_groups,
        total_files_grouped=summary.total_files_grouped,
        total_bytes_grouped=summary.total_bytes_grouped,
    )
