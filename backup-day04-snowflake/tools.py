"""The warehouse tools Claude uses to explore and query Snowflake by itself.

Three tools, served in-process as the MCP server "warehouse":
- describe_table: list the tables, or the columns of one table
- sample_values: the values in a column, or the closest matches to a word (spelling check)
- run_query: run one read-only SELECT

Every tool reaches Snowflake through agent.db, so the read-only check, the timeout and the row cap
in db.py apply to all of them. A failure comes back with is_error and a hint on what to do next.
"""

import asyncio
import json
import re
from collections.abc import Callable
from typing import Annotated

from claude_agent_sdk import create_sdk_mcp_server, tool

from agent import db

# Only these schemas can be explored or queried (the read-only role can't see the others either).
SCHEMAS = ("GOLD_3", "SILVER_3")
# A table name: SCHEMA.TABLE, letters, digits and underscores only, so it can't carry any SQL.
TABLE_NAME = re.compile(r"^(?:RETAIL_DW\.)?(GOLD_3|SILVER_3)\.([A-Z0-9_]+)$", re.IGNORECASE)
SAMPLE_LIMIT = 50


def ok(summary: str, payload: object) -> dict:
    """A successful tool result: a one-line summary (the chat shows it on the step), then the JSON."""
    return {"content": [{"type": "text", "text": f"{summary}\n{json.dumps(payload, indent=1, default=str)}"}]}


def error(message: str, hint: str) -> dict:
    """A failed tool result: is_error tells Claude it failed, the hint tells it what to try next."""
    return {"content": [{"type": "text", "text": f"Error: {message}\nHint: {hint}"}], "is_error": True}


def hint_for(message: str) -> str:
    """Turn a Snowflake or guardrail error into advice Claude can act on."""
    text = message.lower()
    if "invalid identifier" in text:
        return "A column name is wrong. Call describe_table on the table to see its exact column names."
    if "does not exist or not authorized" in text:
        return "That table doesn't exist here. Call describe_table with no table to list the tables you can use."
    if "syntax error" in text:
        return "Fix the Snowflake SQL syntax and run it again."
    if "only select" in text or "not allowed" in text or "one statement" in text:
        return "Write a single read-only SELECT (a WITH ... SELECT is fine), with no other statement."
    if "timeout" in text or "canceled" in text:
        return "The query ran too long. Filter to a shorter period or aggregate more before returning rows."
    return "Check the table and column names with describe_table, then try again."


async def query(sql: str, params: dict | None = None, limit: int = db.MAX_ROWS) -> list[dict]:
    """Run db.run in a worker thread, so a slow query doesn't block the chat server."""
    return await asyncio.to_thread(db.run, sql, params, limit)


async def find_table(name: str) -> tuple[str, str] | None:
    """Check a SCHEMA.TABLE name against the warehouse; return (schema, table) if it exists."""
    match = TABLE_NAME.match(name.strip())
    if not match:
        return None
    schema, table = match.group(1).upper(), match.group(2).upper()
    rows = await query(
        "SELECT 1 FROM information_schema.tables WHERE table_schema = %(s)s AND table_name = %(t)s",
        {"s": schema, "t": table},
    )
    return (schema, table) if rows else None


def make_tools(on_query: Callable[[str, list[dict]], None]):
    """Build the three tools; on_query(sql, rows) is called after each successful run_query."""

    @tool(
        "describe_table",
        "Look up the warehouse structure. With no table, list every table you can query, with its "
        "row count. With a table such as GOLD_3.FCT_SALES, list its columns and data types. Call "
        "this before writing SQL against a table whose columns you haven't seen yet.",
        {"table": Annotated[str, "SCHEMA.TABLE, e.g. GOLD_3.DIM_LOCN; leave empty to list all tables"]},
    )
    async def describe_table(args: dict) -> dict:
        name = (args.get("table") or "").strip()
        try:
            if not name:
                rows = await query(
                    "SELECT table_schema || '.' || table_name AS table_name, row_count "
                    "FROM information_schema.tables WHERE table_schema IN ('GOLD_3', 'SILVER_3') "
                    "ORDER BY table_schema, table_name"
                )
                return ok(f"{len(rows)} tables", rows)
            found = await find_table(name)
            if not found:
                return error(f"No table called {name}.", "Call describe_table with no table to list the tables.")
            rows = await query(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = %(s)s AND table_name = %(t)s ORDER BY ordinal_position",
                {"s": found[0], "t": found[1]},
                limit=500,
            )
            return ok(f"{len(rows)} columns", {"table": ".".join(found), "columns": rows})
        except db.QueryError as e:
            return error(str(e), hint_for(str(e)))

    @tool(
        "sample_values",
        "See the values stored in a text column, to filter on them with the exact spelling. Without "
        "search, return the most common values with their row counts. With search, return the values "
        "closest to that word, even when the user misspelt it or used different case or spacing "
        "(e.g. 'westcoast' finds 'West Coast'). Always use this before filtering on a name the user typed.",
        {
            "table": Annotated[str, "SCHEMA.TABLE, e.g. GOLD_3.DIM_LOCN"],
            "column": Annotated[str, "Column name, e.g. REGION_NAME"],
            "search": Annotated[str, "Optional word to match, as the user wrote it; empty for the most common values"],
        },
    )
    async def sample_values(args: dict) -> dict:
        name, column = (args.get("table") or "").strip(), (args.get("column") or "").strip().upper()
        search = (args.get("search") or "").strip()
        try:
            found = await find_table(name)
            if not found:
                return error(f"No table called {name}.", "Call describe_table with no table to list the tables.")
            exists = await query(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = %(s)s AND table_name = %(t)s AND column_name = %(c)s",
                {"s": found[0], "t": found[1], "c": column},
            )
            if not exists:
                return error(f"{found[1]} has no column called {column}.", "Call describe_table on it to see its columns.")
            # Names are checked above against the warehouse's own catalogue, so quoting them is safe.
            source = f'{found[0]}."{found[1]}"'
            col = f'"{column}"'
            if search:
                rows = await query(
                    f"SELECT {col} AS value, COUNT(*) AS row_count, "
                    f"JAROWINKLER_SIMILARITY(LOWER(REPLACE({col}::STRING, ' ', '')), "
                    f"LOWER(REPLACE(%(w)s, ' ', ''))) AS similarity "
                    f"FROM {source} WHERE {col} IS NOT NULL GROUP BY 1 ORDER BY similarity DESC, row_count DESC",
                    {"w": search},
                    limit=10,
                )
            else:
                rows = await query(
                    f"SELECT {col} AS value, COUNT(*) AS row_count FROM {source} "
                    f"GROUP BY 1 ORDER BY row_count DESC",
                    limit=SAMPLE_LIMIT,
                )
            if search and rows:
                summary = f"closest to '{search}': {rows[0]['value']}"
            else:
                summary = f"{len(rows)} values"
            return ok(summary, {"table": ".".join(found), "column": column, "values": rows})
        except db.QueryError as e:
            return error(str(e), hint_for(str(e)))

    @tool(
        "run_query",
        "Run one read-only Snowflake SELECT (WITH ... SELECT is fine) on RETAIL_DW and get the rows "
        "back as JSON, at most 100. Use fully qualified table names such as GOLD_3.FCT_SALES. Anything "
        "that changes data is refused. Aggregate in SQL rather than fetching raw rows.",
        {"sql": Annotated[str, "The SELECT statement to run"]},
    )
    async def run_query(args: dict) -> dict:
        sql = args.get("sql") or ""
        try:
            rows = await query(sql, limit=db.MAX_ROWS + 1)
        except db.QueryError as e:
            return error(str(e), hint_for(str(e)))
        truncated = len(rows) > db.MAX_ROWS
        rows = rows[: db.MAX_ROWS]
        on_query(sql, rows)
        note = f"First {db.MAX_ROWS} rows only; aggregate further for a complete answer." if truncated else ""
        summary = f"{len(rows)} rows" + (" (more were cut off)" if truncated else "")
        return ok(summary, {"row_count": len(rows), "truncated": truncated, "note": note, "rows": rows})

    return [describe_table, sample_values, run_query]


def warehouse_server(on_query: Callable[[str, list[dict]], None]):
    """The in-process MCP server Claude sees as `warehouse` (tools mcp__warehouse__*)."""
    return create_sdk_mcp_server(name="warehouse", version="1.0.0", tools=make_tools(on_query))
