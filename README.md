# Retail agent: bootcamp starter

The app you build over the ten days of the Ycotek bootcamp's AI module: a chat that answers
questions about the retail warehouse in plain English.

You need Docker, [just](https://just.systems/man/en/packages.html) and an Anthropic API key.

```bash
cp .env.example .env     # add your Anthropic API key
just start               # builds the app, loads the warehouse once, serves the chat
```

Then open http://localhost:8501. The first start builds the image and loads the seeded warehouse,
which takes a few minutes; later starts take seconds.

The app runs in Docker with this folder mounted, so your edits reload by themselves. Claude works
inside the container too, so the commands it runs can't reach the rest of your laptop.

```bash
just check 1             # the day's check, with just start running; `all` runs days 3 to 9
just ask "Net sales by region on 1-5 October 2026?"   # one question from the command line
just stop                # stop everything; the warehouse keeps its data
just install             # optional: a local environment, so your editor knows the packages
```

## What is already here

- `app/` is the chat UI. Don't edit it. It calls `answer()` and draws whatever fields of the
  returned `Answer` (`app/contract.py`) are filled.
- `agent/answer.py` hands each chat question to `agent/run_agent.py`, the one way in for the chat
  and `just ask`, so no path skips a guard or the mask.
- `agent/tools.py` holds the warehouse tools Claude calls, served by the in-process MCP server
  `warehouse`.
- `agent/guards.py` holds the input guard, the SQL guard, masking and the decision log.
- `agent/session.py` saves each chat's session, private to its owner.
- `agent/db.py` reads Snowflake through the read-only role, with a row cap and a time limit.
- `agent/prompts.py` builds the system prompt from the warehouse docs, and the report writer's brief.
- `agent/reply.py` defines `SqlReply`, the structured shape Claude answers in.
- `docs/` describes the warehouse for the agent: tables, metric definitions and query rules.
- `db/seed.py` builds a seeded copy of the Gold layer, for days 1–2 and as a fallback later.
- `checks/` holds each day's check questions and the checker behind `just check`.
- `playground/` is a small file with bugs, for day 1. `git checkout playground/` puts it back.

## Progress

### Day 1: Connect Claude to the chat
`answer()` calls Claude with `query()` from the Agent SDK, with the `Read`, `Edit`, `Glob` and
`Bash` tools and `permission_mode="acceptEdits"`. It calls `record_steps()` on every message so
tool calls show as steps, and yields the `Answer` after each one so the chat updates live. The
final `ResultMessage` sets the text and the cost.

### Day 2: From general agent to SQL writer
Claude no longer has tools. Instead:

- **System prompt** (`agent/prompts.py`): `docs/schema.md`, `docs/rules.md` and `docs/metrics.md`
  wrapped in `<schema>`, `<rules>` and `<metrics>` tags, plus the role, context, rules (warehouse
  questions only, listed tables and columns only, read-only `SELECT`, say so when the data can't
  answer) and output format.
- **Structured output** (`agent/reply.py`): `SqlReply` with optional `sql`, `explanation` and
  `reply`, passed as `output_format`.
- **Options**: `tools=[]`, `permission_mode="dontAsk"`, `setting_sources=[]`,
  `max_budget_usd=0.50`.

The chat shows the explanation with the SQL in a code block, or the plain reply. The SQL is not
run yet. Tested with:

| Question | Result |
|---|---|
| What were net sales for the web store in July 2026? | SQL with `SUM(gross_sales_amount - discount_amount)`, web store, July 2026 |
| Which tables are in the warehouse? | Plain reply listing the tables, no SQL |
| What's the weather today? | Declines: warehouse questions only |
| What's the profit by department? | Says there are no cost columns, so profit can't be computed |

The prompt reads `docs/` once at start-up; restart the app after editing those files.

### Day 3: Run the SQL and answer from real data
The SQL now runs, and Claude answers from the rows it returns.

- **`agent/db.py`**: `run(sql)` connects with `DATABASE_URL` (psycopg), returns at most 100 rows
  as dicts, and turns `Decimal` into `float` and dates into ISO strings.
- **`agent/prompts.py`**: the context says the SQL runs and failures come back as errors; a new
  rule says every number must come from the rows; the format asks for `_pct` columns out of 100,
  money in Rs with thousands separators, percentages to one decimal and the period used.
- **`agent/answer.py`**: two passes with retries (`RETRIES = 3`, `for/else`).
  1. Pass 1 asks for the SQL (structured output, as on day 2).
  2. `db.run()` runs it. On a `psycopg.Error` the first line of the error goes back to Claude,
     resuming the same session (`options.resume = session_id`), so it can fix its SQL.
  3. Pass 2 sends the rows back with `output_format=None`, and Claude answers in one to three
     plain sentences. The SQL and rows are stored on the `Answer` for the UI.

Tested with:

| Question | Result |
|---|---|
| What were net sales last month? | Rs 124,208,283.05 for October 2026, with SQL and a data table |
| Top 5 departments by net sales this year | Womenswear, Menswear, Kids, Accessories, Footwear with figures |
| Net sales by region for October 2026 | Central, West and East with figures |
| Which tables are in the warehouse? | Plain reply, no SQL |
| Forced SQL error on the first try | Claude retried once and answered correctly |

`just check 3` scores 6/6 (5/5 test questions, 1/1 refusals).

### Day 3 on Snowflake
The agent now queries the Snowflake warehouse `RETAIL_DW` instead of the seeded Postgres copy.
The Postgres versions of the changed files are kept in `backup-day03-postgres/`.

- **Settings**: `SNOWFLAKE_ACCOUNT`, `_USER`, `_PASSWORD`, `_WAREHOUSE`, `_DATABASE`, `_SCHEMA`,
  `_ROLE` in `.env`. No credentials are in the code. Restart the app after changing them.
- **`agent/db.py`**: `snowflake-connector-python`. Before a query reaches Snowflake it must be one
  `SELECT` (or `WITH`) with no data-changing keyword; queries stop after 60 seconds; at most 100
  rows come back. Refusals and Snowflake errors raise `db.QueryError`, which `answer.py` sends back
  to Claude for a retry.
- **`docs/`**: rewritten for `GOLD_3` and `SILVER_3`. Key rules: `GOLD_3.FCT_SALES` holds only
  1–5 October 2026, so other periods use `SILVER_3.HISTORICAL_SALES_CLEAN`; voids are left out;
  USD and CAD are never added together; Gold inventory is missing about 1,357 rows a day.
- **Connection test**: `docker compose exec app python db/test_snowflake.py`.
- `just check 3` no longer applies: its expected numbers come from the Postgres seed.

The agent connects as `RETAIL_AGENT_RO`, a role that can only `SELECT` on `RETAIL_DW.GOLD_3` and
`RETAIL_DW.SILVER_3` (created with `db/snowflake_readonly_role.sql`), so Snowflake itself refuses
any write even if the code's keyword check missed one.

### Day 4: Claude explores and queries by itself
The fixed pipeline (write SQL → run it → answer, with a retry loop) is gone. Claude now has three
tools and decides itself what to look up and what to run. The Day 3 Snowflake version is kept in
`backup-day03-snowflake/`.

- **`agent/tools.py`**: three `@tool` functions served in-process by
  `create_sdk_mcp_server(name="warehouse")`:
  - `describe_table`: with no table, lists the `GOLD_3` and `SILVER_3` tables with row counts; with
    one, lists its columns and types.
  - `sample_values`: the most common values in a column, or with `search` the closest stored values
    to a word (Snowflake `JAROWINKLER_SIMILARITY`, ignoring case and spaces), so "westcoast" finds
    `West Coast`.
  - `run_query`: one read-only `SELECT` through `db.run`, at most 100 rows. The last successful
    query fills the chat's SQL panel and data table.
  - Table and column names are checked against Snowflake's catalogue before use, and search words are
    passed as bind parameters, so no tool input can inject SQL.
  - A failure returns `is_error: True` with a hint, e.g. "A column name is wrong. Call
    describe_table…", and Claude tries again.
- **`agent/answer.py`**: one `query()` with `mcp_servers={"warehouse": …}`, `tools=[]` (no built-in
  tools), `allowed_tools=["mcp__warehouse__*"]`, `permission_mode="dontAsk"`, `max_turns=15`.
- **`agent/prompts.py`**: `schema.md` is no longer in the prompt; `rules.md` and `metrics.md` stay,
  plus instructions to check columns with `describe_table` and names with `sample_values`.
- **`agent/db.py`**: `run()` takes bind `params` and a row `limit`; Snowflake errors keep their full
  text (the useful part, e.g. "invalid identifier", is on the second line).

Tested:

| Check | Result |
|---|---|
| "net sales in westcoast for 1 to 5 october 2026" | `sample_values` matched `West Coast`; 9,185,328.16 USD |
| Each tool call shows as a step | 4 steps: sample_values, describe_table ×2, run_query, each with input and result |
| Only the allowed tools can run | Claude's tool list is exactly the three `mcp__warehouse__` tools; asking it to read `.env` is refused |
| Forced SQL error | Step marked as an error with its hint; Claude fixed the query and answered |
| Bad tool input (unknown table, injected column name, `DELETE`) | Returned `is_error` with a hint; nothing ran |

`.env` also sets `HOST_UID` and `HOST_GID` (the same values `just start` uses), so starting with
plain `docker compose up` runs the app as your user and it can save its session files in `.home/`.

### Days 5 to 10, ported from the course branches to Snowflake
The course's `day-05` to `day-10` branches are written for the Postgres seed (`gold.fact_sales`,
`etl.load_runs`, Rs). Their features are ported here onto the Snowflake agent, keeping the
`GOLD_3`/`SILVER_3` names, `db.QueryError`, the tool names and the USD/CAD format. The Day 4 files
are kept in `backup-day04-snowflake/`.

- **Guards** (`agent/guards.py`, day 5–6): a question is refused before any query runs if it tries
  prompt injection, asks for customers' contact details in bulk, or is off topic (a small classifier
  call). Every `run_query` passes a `PreToolUse` hook that applies `db.check()`; a `PostToolUse` hook
  masks names, emails and phone numbers before Claude reads the rows. Each decision is appended to
  `.decisions.jsonl`.
- **`ask_user`** (day 5): for an unclear question ("how are we doing?") Claude offers 2 or 3
  choices, which the chat shows as buttons.
- **Report writer** (day 7): "summarise …" questions go to a `report-writer` subagent that sees only
  the rows Claude hands it; Claude checks its numbers before answering.
- **Sessions** (`agent/session.py`, day 8): a chat remembers earlier questions and is private to the
  user who started it. RETAIL_DW has no ETL load log, so `db.last_loaded_at()` uses
  `MAX(LOADED_AT)` from `GOLD_3.FCT_SALES`: when that changes, the chat starts fresh and says why.
- **One way in** (`agent/run_agent.py`, day 9): the chat and `just ask` share the same guards,
  hooks and tools.
- **Run-through** (`DEMO.md`, day 10): one conversation that shows every ability.
- **Send button fix** (main): `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` in `docker-compose.yml`.

### Charts
The chat page could always draw a chart (`Answer.chart`), but nothing filled it in. The new
`show_chart` tool does: after a query that compares categories or follows a measure over time,
Claude calls it with `type` (`bar` or `line`), the `x` column and the numeric `y` column. The tool
checks both columns against the last query's rows, so a wrong name comes back as an error with the
real column names. A later query on a data table clears the chart, so it always matches the table.

## Your own Gold layer

From day 3 the agent queries the Gold layer you built in Module 2. Set `APP_DATABASE_URL` in `.env`
to a read-only role on it, using `host.docker.internal` for a database on your machine, then
restart. For day 6, `WAREHOUSE_ADMIN_URL=… just customers` adds loyalty customers to it.

Each day's finished result lives on the `day-NN` branch, published after that day's check.
