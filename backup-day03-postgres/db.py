"""Run one query on the warehouse."""

import os
from decimal import Decimal

import psycopg

# Claude reads every row it gets back, so a large result would swamp its context.
MAX_ROWS = 100


def run(sql: str) -> list[dict]:
    """Run one query and return at most MAX_ROWS rows."""
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(sql)
        columns = [c.name for c in cur.description]
        return [dict(zip(columns, map(plain, row))) for row in cur.fetchmany(MAX_ROWS)]


def plain(value):
    """Turn a database value into one JSON can carry."""
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value
