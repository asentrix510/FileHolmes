"""SQLite database connection, schema, and repository exports."""

from fileholmes.db.connection import connect_db, initialize_schema
from fileholmes.db.repository import FileRepository

__all__ = ["FileRepository", "connect_db", "initialize_schema"]
