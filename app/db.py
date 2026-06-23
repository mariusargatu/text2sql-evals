"""ClickHouse helpers: connect, run a read query, seed from the SQL files.

Connection params come from the environment with local-dev defaults so the same
code runs against `docker compose up` locally and the CI service container.
"""

from __future__ import annotations

import os
from pathlib import Path

import clickhouse_connect
from dotenv import load_dotenv

load_dotenv()

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schema"


def get_client():
    """A ClickHouse client bound to the configured database."""
    return clickhouse_connect.get_client(
        host=os.getenv("CLICKHOUSE_HOST", "localhost"),
        port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
        username=os.getenv("CLICKHOUSE_USER", "default"),
        password=os.getenv("CLICKHOUSE_PASSWORD", ""),
        database=os.getenv("CLICKHOUSE_DB", "marketing"),
    )


def run_query(sql: str) -> list[dict]:
    """Run a read query and return rows as a list of dicts."""
    client = get_client()
    try:
        result = client.query(sql)
        return [dict(zip(result.column_names, row)) for row in result.result_rows]
    finally:
        client.close()


def scalar(sql: str):
    """Return the single top-left value of a query (used for ground-truth checks)."""
    rows = run_query(sql)
    if not rows:
        return None
    return next(iter(rows[0].values()))


def _statements(sql_text: str) -> list[str]:
    """Split a .sql file into individual statements, dropping comments/blanks."""
    lines = [ln for ln in sql_text.splitlines() if not ln.strip().startswith("--")]
    joined = "\n".join(lines)
    return [s.strip() for s in joined.split(";") if s.strip()]


def run_seed() -> None:
    """Create tables and load seed data. Idempotent enough for repeated CI runs."""
    client = get_client()
    try:
        client.command(
            f"CREATE DATABASE IF NOT EXISTS {os.getenv('CLICKHOUSE_DB', 'marketing')}"
        )
        for stmt in _statements((SCHEMA_DIR / "01_schema.sql").read_text()):
            client.command(stmt)
        # Truncate so re-seeding a long-lived local container doesn't double rows.
        for table in ("campaigns", "events"):
            client.command(f"TRUNCATE TABLE IF EXISTS {table}")
        for stmt in _statements((SCHEMA_DIR / "02_seed.sql").read_text()):
            client.command(stmt)
    finally:
        client.close()


if __name__ == "__main__":
    run_seed()
    print("seeded:", run_query("SELECT count() AS n FROM events"))
