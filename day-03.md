# Day 3: Run the SQL and Answer from Real Data

## Goal

Close the loop: Claude writes the SQL, your code runs it on the warehouse, the rows come
back to Claude, and Claude answers the manager in plain English using real numbers. If the
query fails, Claude retries with the error message.

---

## What changes from Day 2

Day 2 wrote SQL but never ran it. Today you **execute the SQL** and feed the results back.

| Day 2                                     | Day 3                                                              |
| ----------------------------------------- | ------------------------------------------------------------------ |
| Claude writes SQL, the UI shows it as-is  | Claude writes SQL, your code runs it, Claude answers from the rows |
| No database connection from agent code    | New `agent/db.py` connects and runs queries                        |
| One-shot: if the SQL is wrong, it's wrong | Retry loop: if the query fails, Claude sees the error and fixes it |
| No real numbers in the answer             | Every number in the answer comes from the warehouse                |

---

## Files you create and edit

### 1. Create `agent/db.py` — run queries on the warehouse

A small module with one function, `run(sql)`, that:

- Connects to the warehouse using the `DATABASE_URL` environment variable (already set in
  Docker).
- Executes the SQL with `psycopg`.
- Returns the rows as a list of dicts (`[{"column": value, ...}, ...]`), capped at 100 rows
  — Claude reads every row, so a large result would swamp its context.
- Converts database types to JSON-friendly values: `Decimal` to `float`, dates/times to
  ISO strings.

### 2. Update `agent/prompts.py` — tell Claude its SQL runs now

Two changes to the system prompt:

- **Context**: update from "nothing runs your SQL yet" to "your SQL runs on the warehouse,
  and the rows come back to you to answer from; a query that fails comes back with the
  database's error."
- **Rules**: add that when rows come back, every number in the answer must come from them —
  no estimating or remembering.
- **Format**: add formatting guidance — percentages out of 100 in `_pct` columns, money in
  Rs with thousands separators, percentages to one decimal place, and state the period used.

### 3. Update `agent/answer.py` — the two-pass loop with retries

This is the big change. The flow becomes:

**Pass 1 — Get the SQL:**
Same as day 2: call `query()` with the question, get back a `SqlReply` with SQL.

**Execute it:**
Call `db.run(out.sql)`. If it throws a `psycopg.Error`, extract the first line of the error
message and send it back to Claude as a new prompt asking it to fix the SQL. Resume the
same session so Claude sees its own previous reply and what went wrong.

**Pass 2 — Answer from the rows:**
If the query succeeds, send the rows back to Claude in a follow-up prompt: "The query
returned these rows: ... Answer in one to three sentences, using only these numbers." This
time, turn off `output_format` (set to `None`) so Claude replies in plain text. Store the
SQL and rows on the `Answer` so the UI can display them.

**Retry loop:**
Wrap the whole thing in a loop of up to 3 retries. If Claude can't produce a working query
after all retries, show an error message.

Key details:

- Use `session_id` from `ResultMessage` and pass it back via `options.resume` so each retry
  continues the same conversation.
- Set `RETRIES = 3` as a constant.
- Use Python's `for/else` pattern: the `else` block runs if all retries are exhausted.

---

## Key concepts

### Two-pass prompting

Claude first generates SQL (structured output), then answers from the results (free text).
Separating these lets you:

- Validate and run the SQL between passes
- Give Claude the actual data to answer from, so it doesn't hallucinate numbers

### Session resumption

`message.session_id` identifies the conversation. Passing it back as `options.resume` lets
Claude see its previous messages. This is essential for retries — Claude needs to see what
it wrote and what error came back to fix it properly.

### Error recovery

Instead of failing on a bad query, you catch `psycopg.Error`, extract the message, and ask
Claude to fix it. This handles typos in column names, wrong joins, syntax errors, etc. The
retry loop gives Claude up to 3 chances to get it right.

---

## Test it

Save your files. The app hot-reloads.

Go to http://localhost:8501 and try:

- _"What were net sales last month?"_ — should return a real number in Rs from the warehouse.
- _"Top 5 departments by net sales this year"_ — should return SQL, run it, and answer with
  actual figures.
- _"Net sales by region for October 2026"_ — should handle the Dashain lift period with real
  data.
- _"Which tables are in the warehouse?"_ — should still answer without SQL (plain reply).

Check that:

- The SQL panel shows the query that ran.
- The data table shows the returned rows.
- The text answer uses only numbers from those rows.
- If you ask something that causes a SQL error, Claude retries and recovers.

---

## If you get stuck

```bash
git diff origin/day-02..origin/day-03 -- agent/
```

Or grab the finished files:

```bash
git checkout origin/day-03 -- agent/answer.py agent/db.py agent/prompts.py
```

---

## Key takeaways

- **Close the loop.** An agent that generates SQL but doesn't run it is a toy. Running it
  and feeding results back makes it a real tool.
- **Two-pass > one-pass.** Generate, execute, then summarise. Each step is simpler and more
  reliable than trying to do everything at once.
- **Let Claude fix its own mistakes.** Retry with the error message is simpler and more
  robust than trying to validate SQL yourself.
- **Cap the rows.** Claude reads everything you send it. 100 rows is enough to answer almost
  any question; 10,000 rows wastes tokens and confuses the model.
