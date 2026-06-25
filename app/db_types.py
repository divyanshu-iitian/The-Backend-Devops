"""Cross-dialect column types.

Production runs on PostgreSQL (native UUID + JSONB). The test suite uses an
in-memory SQLite database, which cannot compile the Postgres-specific types.
These variants render as the native Postgres types on Postgres and fall back to
portable types everywhere else, so the same models work in both environments.
"""
from sqlalchemy import JSON, Uuid
from sqlalchemy.dialects.postgresql import JSONB


def guid():
    """UUID column type — native UUID on Postgres, CHAR on SQLite."""
    return Uuid(as_uuid=True)


def json_type():
    """JSON column type — JSONB on Postgres, generic JSON elsewhere."""
    return JSON().with_variant(JSONB(), "postgresql")
