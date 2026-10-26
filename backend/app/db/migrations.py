"""Versioned SQLite upgrades for this local application. Never rewrite unknown schemas."""

from datetime import UTC, datetime

from sqlalchemy import inspect, text

from .models import Base

CURRENT_VERSION = 2


def migrate(engine):
    if engine.dialect.name != "sqlite":
        raise RuntimeError("Only SQLite migrations are implemented")
    with engine.begin() as conn:
        tables = set(inspect(conn).get_table_names())
        known = {"workspaces", "documents", "conversations", "messages"}
        if tables - known - {"schema_migrations"}:
            raise RuntimeError(
                "Use a dedicated application database; unrecognized tables were found."
            )
        if tables & known and not known <= tables:
            raise RuntimeError("Incomplete application schema. Restore a backup before migration.")
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at VARCHAR NOT NULL)"
            )
        )
        version = conn.execute(text("SELECT MAX(version) FROM schema_migrations")).scalar() or 0
        if version > CURRENT_VERSION:
            raise RuntimeError(
                "Database schema is newer than this application; do not downgrade the code."
            )
        if not tables & known:
            Base.metadata.create_all(conn)
        else:
            columns = {c["name"] for c in inspect(conn).get_columns("documents")}
            required = {
                "id",
                "workspace_id",
                "filename",
                "sha256",
                "status",
                "pages",
                "chunks",
                "size",
                "progress",
                "created_at",
                "error",
                "warning",
            }
            if not required <= columns:
                raise RuntimeError(
                    "Unrecognized legacy document schema; restore a compatible backup."
                )
            if "cleanup_attempts" not in columns:
                conn.execute(
                    text(
                        "ALTER TABLE documents ADD COLUMN cleanup_attempts INTEGER NOT NULL DEFAULT 0"
                    )
                )
            if "deleted_at" not in columns:
                conn.execute(text("ALTER TABLE documents ADD COLUMN deleted_at VARCHAR"))
        if conn.execute(text("PRAGMA foreign_key_check")).fetchone():
            raise RuntimeError(
                "Database contains orphan records. Repair a backup before starting the application."
            )
        now = datetime.now(UTC).isoformat()
        for revision in range(1, CURRENT_VERSION + 1):
            conn.execute(
                text("INSERT OR IGNORE INTO schema_migrations(version,applied_at) VALUES (:v,:t)"),
                {"v": revision, "t": now},
            )
