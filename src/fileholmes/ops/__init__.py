"""Safe, previewable, and undoable filesystem operation controls."""

from fileholmes.ops.safe_ops import (
    OperationPreview,
    OperationRecord,
    OperationType,
    UnsafePathError,
    execute_operation,
    list_operation_history,
    preview_operation,
    safe_delete_file,
    send_to_recycle_bin,
    undo_operation,
    validate_safe_path,
)

__all__ = [
    "OperationPreview",
    "OperationRecord",
    "OperationType",
    "UnsafePathError",
    "execute_operation",
    "list_operation_history",
    "preview_operation",
    "safe_delete_file",
    "send_to_recycle_bin",
    "undo_operation",
    "validate_safe_path",
]
