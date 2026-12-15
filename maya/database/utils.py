"""Compatibility imports for the original SQLite helpers."""

from maya.database.connection import (
    SQLITE_BUSY_TIMEOUT_MS,
    SQLITE_CONNECTION_PRAGMAS,
    SQLITE_CONNECTION_TIMEOUT_SECONDS,
    DatabaseConnection,
)

__all__ = ["DatabaseConnection", "SQLITE_BUSY_TIMEOUT_MS", "SQLITE_CONNECTION_PRAGMAS", "SQLITE_CONNECTION_TIMEOUT_SECONDS"]
