"""Run one query on the Snowflake warehouse, safely.

Settings come from environment variables (see .env): SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER,
SNOWFLAKE_PASSWORD, SNOWFLAKE_WAREHOUSE, SNOWFLAKE_DATABASE, SNOWFLAKE_SCHEMA, SNOWFLAKE_ROLE.
Nothing secret is written in this file.
"""

import os
import re
from datetime import date, datetime, time
from decimal import Decimal

import snowflake.connector
from snowflake.connector.errors import Error as SnowflakeError

# Claude reads every row it gets back, so a large result would swamp its context.
MAX_ROWS = 100
# Stop any query that runs longer than this, so one bad question can't burn warehouse credits.
TIMEOUT_SECONDS = 60

# Only plain reads are allowed: the query must start with SELECT or WITH ...
READ_ONLY_START = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)
# ... and must not contain a keyword that changes data or settings, anywhere.
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|merge|create|alter|drop|truncate|grant|revoke|copy|put|"
    r"remove|call|execute|use|unset|begin|commit|rollback|undrop)\b",
    re.IGNORECASE,
)


class QueryError(Exception):
    """A query refused here or failed in Snowflake; its message goes back to Claude."""


def check(sql: str) -> str:
    """Refuse anything that isn't one read-only SELECT, before it reaches Snowflake."""
    sql = sql.strip().rstrip(";").strip()
    # Blank out string literals first, so a value like 'Drop-ship' doesn't look like DROP.
    words = re.sub(r"'(?:[^']|'')*'", "''", sql)
    if ";" in words:
        raise QueryError("Only one statement is allowed.")
    if not READ_ONLY_START.match(words):
        raise QueryError("Only SELECT queries (optionally starting with WITH) are allowed.")
    if found := FORBIDDEN.search(words):
        raise QueryError(f"The keyword {found.group(0).upper()} is not allowed in a read-only query.")
    return sql


def connect():
    """Open a connection with the settings from the environment."""
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.environ["SNOWFLAKE_PASSWORD"],
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE"),
        database=os.environ.get("SNOWFLAKE_DATABASE"),
        schema=os.environ.get("SNOWFLAKE_SCHEMA"),
        role=os.environ.get("SNOWFLAKE_ROLE"),
        session_parameters={"STATEMENT_TIMEOUT_IN_SECONDS": TIMEOUT_SECONDS, "QUERY_TAG": "retail-agent"},
        login_timeout=30,
        enable_server_session_keep_alive_auto_detection=False,  # always log out on close
    )


def run(sql: str, params: dict | None = None, limit: int = MAX_ROWS) -> list[dict]:
    """Run one read-only query and return at most `limit` rows as dicts.

    `params` fills %(name)s placeholders safely, so values never get pasted into the SQL text.
    """
    sql = check(sql)
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            columns = [c.name.lower() for c in cur.description]
            return [dict(zip(columns, map(plain, row))) for row in cur.fetchmany(limit)]
    except SnowflakeError as error:
        # Snowflake puts the useful part ("invalid identifier 'X'") on the second line: keep it all.
        raise QueryError(" ".join(str(error).split())[:500]) from error


def plain(value):
    """Turn a database value into one JSON can carry."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    return value


def last_loaded_at() -> str:
    """Return when the daily Gold feed was last loaded, so a saved chat can tell the data has changed.

    RETAIL_DW has no ETL load log, so the latest LOADED_AT on GOLD_3.FCT_SALES stands in for it.
    """
    rows = run("SELECT MAX(LOADED_AT) AS loaded_at FROM GOLD_3.FCT_SALES")
    return str(rows[0]["loaded_at"]) if rows else "unknown"
