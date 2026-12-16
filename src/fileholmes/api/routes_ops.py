"""Recommendations and safe, dry-run-previewed file operation routes."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status

from fileholmes.api.deps import DbDep
from fileholmes.api.schemas import (
    OperationPreviewResponse,
    OperationRecordResponse,
    OperationRequest,
    OrganizeGroupRequest,
    OrganizeGroupResponse,
    RecommendationResponse,
    RecommendationStatusRequest,
    RevealPathRequest,
    RevealPathResponse,
    SafeDeleteBatchRequest,
    SafeDeleteBatchResponse,
    SafeDeleteBatchSkipped,
    SafeDeleteRequest,
)
from fileholmes.ops import (
    UnsafePathError,
    execute_operation,
    list_operation_history,
    preview_operation,
    safe_delete_file,
    undo_operation,
    validate_safe_path,
)
from fileholmes.recommend import (
    RecommendationItem,
    generate_recommendations,
    list_recommendations,
    update_recommendation_status,
)

router = APIRouter(prefix="/api", tags=["recommendations & operations"])


def _get_allowed_roots(conn: sqlite3.Connection) -> list[Path]:
    """Use explicitly scanned root folders as the allowed workspace boundary."""
    rows = conn.execute(
        "SELECT path FROM folders WHERE parent_id IS NULL ORDER BY path ASC"
    ).fetchall()
    return [Path(str(r["path"])) for r in rows]


def _to_rec_response(item: RecommendationItem) -> RecommendationResponse:
    return RecommendationResponse(
        id=item.id,
        recommendation_type=item.recommendation_type,
        target_path=item.target_path,
        description=item.description,
        reason=item.reason,
        confidence=item.confidence,
        risks=item.risks,
        affected_paths=list(item.affected_paths),
        status=item.status,
        created_at=item.created_at,
    )


@router.get("/recommendations", response_model=list[RecommendationResponse])
def get_recommendations(
    conn: DbDep,
    rec_status: str | None = Query(default=None, alias="status"),
) -> list[RecommendationResponse]:
    items = list_recommendations(conn, status=rec_status)  # type: ignore[arg-type]
    return [_to_rec_response(item) for item in items]


@router.post("/recommendations/generate", response_model=list[RecommendationResponse])
def trigger_recommendations(conn: DbDep) -> list[RecommendationResponse]:
    items = generate_recommendations(conn)
    return [_to_rec_response(item) for item in items]


@router.post("/recommendations/{rec_id}/status", response_model=RecommendationResponse)
def set_recommendation_status(
    rec_id: int,
    payload: RecommendationStatusRequest,
    conn: DbDep,
) -> RecommendationResponse:
    updated = update_recommendation_status(conn, rec_id, payload.status)  # type: ignore[arg-type]
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recommendation {rec_id} not found",
        )
    return _to_rec_response(updated)


@router.post("/ops/preview", response_model=OperationPreviewResponse)
def preview_file_operation(payload: OperationRequest, conn: DbDep) -> OperationPreviewResponse:
    allowed_roots = _get_allowed_roots(conn)
    preview = preview_operation(
        payload.operation_type,  # type: ignore[arg-type]
        payload.source_path,
        payload.destination_path,
        allowed_roots,
    )
    return OperationPreviewResponse(
        operation_type=preview.operation_type,
        source_path=str(preview.source_path),
        destination_path=str(preview.destination_path) if preview.destination_path else None,
        valid=preview.valid,
        summary=preview.summary,
        error=preview.error,
    )


@router.post("/ops/execute", response_model=OperationRecordResponse)
def execute_file_operation(payload: OperationRequest, conn: DbDep) -> OperationRecordResponse:
    allowed_roots = _get_allowed_roots(conn)
    try:
        record = execute_operation(
            conn,
            payload.operation_type,  # type: ignore[arg-type]
            payload.source_path,
            payload.destination_path,
            allowed_roots,
        )
    except UnsafePathError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return OperationRecordResponse(
        id=record.id,
        operation_type=record.operation_type,
        source_path=record.source_path,
        destination_path=record.destination_path,
        status=record.status,
        created_at=record.created_at,
        undone_at=record.undone_at,
    )


@router.post("/ops/undo/{operation_id}", response_model=OperationRecordResponse)
def undo_file_operation(operation_id: int, conn: DbDep) -> OperationRecordResponse:
    allowed_roots = _get_allowed_roots(conn)
    try:
        record = undo_operation(conn, operation_id, allowed_roots)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return OperationRecordResponse(
        id=record.id,
        operation_type=record.operation_type,
        source_path=record.source_path,
        destination_path=record.destination_path,
        status=record.status,
        created_at=record.created_at,
        undone_at=record.undone_at,
    )


@router.get("/ops/history", response_model=list[OperationRecordResponse])
def get_operation_history(conn: DbDep) -> list[OperationRecordResponse]:
    return [
        OperationRecordResponse(
            id=r.id,
            operation_type=r.operation_type,
            source_path=r.source_path,
            destination_path=r.destination_path,
            status=r.status,
            created_at=r.created_at,
            undone_at=r.undone_at,
        )
        for r in list_operation_history(conn)
    ]


def reveal_in_file_manager(target: Path) -> None:
    """Open the OS file manager highlighting `target`."""
    if sys.platform == "win32":
        subprocess.Popen(["explorer.exe", f"/select,{target}"])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target.parent)])


@router.post("/ops/reveal", response_model=RevealPathResponse)
def reveal_file_location(payload: RevealPathRequest, conn: DbDep) -> RevealPathResponse:
    """Validate `payload.path`, open its folder in Explorer, or mark missing files deleted."""
    allowed_roots = _get_allowed_roots(conn)
    try:
        resolved = validate_safe_path(payload.path, allowed_roots, allow_root_itself=False)
    except UnsafePathError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not resolved.exists():
        with conn:
            conn.execute(
                "UPDATE files SET scan_status = 'deleted' WHERE path = ?",
                (str(resolved),),
            )
        return RevealPathResponse(opened=False, path=str(resolved), missing=True)

    reveal_in_file_manager(resolved)
    return RevealPathResponse(opened=True, path=str(resolved), missing=False)


@router.post("/ops/safe-delete", response_model=OperationRecordResponse)
def safe_delete_endpoint(payload: SafeDeleteRequest, conn: DbDep) -> OperationRecordResponse:
    """Safely send a file to the Recycle Bin after path and duplicate checks."""
    allowed_roots = _get_allowed_roots(conn)
    try:
        record = safe_delete_file(
            conn,
            payload.path,
            allowed_roots,
            require_duplicate=payload.require_duplicate,
        )
    except UnsafePathError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc

    return OperationRecordResponse(
        id=record.id,
        operation_type=record.operation_type,
        source_path=record.source_path,
        destination_path=record.destination_path,
        status=record.status,
        created_at=record.created_at,
        undone_at=record.undone_at,
    )


@router.post("/ops/safe-delete-batch", response_model=SafeDeleteBatchResponse)
def safe_delete_batch_endpoint(
    payload: SafeDeleteBatchRequest,
    conn: DbDep,
) -> SafeDeleteBatchResponse:
    """Safely send multiple duplicate files to the Recycle Bin, keeping at least one copy."""
    allowed_roots = _get_allowed_roots(conn)
    deleted_paths: list[str] = []
    skipped: list[SafeDeleteBatchSkipped] = []

    for raw_path in payload.paths:
        try:
            record = safe_delete_file(
                conn,
                raw_path,
                allowed_roots,
                require_duplicate=payload.require_duplicate,
            )
            deleted_paths.append(record.source_path)
        except (UnsafePathError, OSError) as exc:
            skipped.append(SafeDeleteBatchSkipped(path=raw_path, reason=str(exc)))

    return SafeDeleteBatchResponse(deleted_paths=deleted_paths, skipped=skipped)


@router.post("/ops/organize-group", response_model=OrganizeGroupResponse)
def organize_group_endpoint(
    payload: OrganizeGroupRequest,
    conn: DbDep,
) -> OrganizeGroupResponse:
    """Create destination folder if needed and safely move grouped files with undo history."""
    allowed_roots = _get_allowed_roots(conn)
    try:
        dest_dir = validate_safe_path(
            payload.destination_folder, allowed_roots, allow_root_itself=False
        )
    except UnsafePathError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    operation_ids: list[int] = []
    if not dest_dir.exists():
        try:
            mkdir_rec = execute_operation(conn, "mkdir", str(dest_dir), None, allowed_roots)
            operation_ids.append(mkdir_rec.id)
        except (UnsafePathError, OSError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc

    moved_paths: list[str] = []
    skipped: list[SafeDeleteBatchSkipped] = []
    for raw_path in payload.paths:
        src_path = Path(raw_path)
        dest_file = dest_dir / src_path.name
        try:
            rec = execute_operation(conn, "move", raw_path, str(dest_file), allowed_roots)
            moved_paths.append(rec.source_path)
            operation_ids.append(rec.id)
        except (UnsafePathError, OSError) as exc:
            skipped.append(SafeDeleteBatchSkipped(path=raw_path, reason=str(exc)))

    return OrganizeGroupResponse(
        destination_folder=str(dest_dir),
        moved_paths=moved_paths,
        operation_ids=operation_ids,
        skipped=skipped,
    )
