# Day 2: From General Agent to SQL Writer

## Goal

Turn the general-purpose Claude agent from day 1 into a focused SQL writer. By the end of
this session, the chat should take a question about retail sales, write the SQL that answers
it, and show the query with a one-sentence explanation — but not run the query yet.

---

## What changes from Day 1

On day 1 Claude had file tools and could do anything. Today you **take those tools away** and
give Claude domain knowledge and structure instead:

| Day 1 | Day 2 |
|-------|-------|
| Claude reads files at runtime with `Read`, `Glob`, `Bash` | Claude gets the warehouse docs baked into its system prompt |
| Free-text answers | Structured output: SQL + explanation, or a plain reply |
| No guardrails | Rules: stay on-topic, read-only SQL, known tables only |

---

## Files you create and edit

You'll create two new files and modify one:

### 1. Create `agent/prompts.py` — the system prompt

This file builds Claude's system prompt from the warehouse docs (`docs/schema.md`,
`docs/rules.md`, `docs/metrics.md`). The prompt should contain:

- **The warehouse docs** — read each file and wrap it in an XML tag so Claude can reference
  the schema, query rules, and metric definitions.
- **A role** — tell Claude it answers managers' questions about retail sales, writing SQL when
  a number is needed.
- **Context** — the warehouse is Postgres, nothing runs the SQL yet, so mistakes go straight
  to the manager.
- **Rules** — only answer warehouse questions; follow query rules and metric definitions;
  use only listed tables and columns; write read-only SELECTs only; if the data can't answer
  the question, say so instead of guessing.
- **Format** — answer with `sql` and a one-sentence `explanation`, or with `reply` alone
  when no query is needed.

Tip: use a helper function to read each doc file and wrap it in a tag like
`<schema>...</schema>`, then concatenate them at the top of the prompt.

### 2. Create `agent/reply.py` — the structured output model

A Pydantic model called `SqlReply` with three optional fields:

- `sql: str | None` — the SQL query
- `explanation: str | None` — one sentence about what it computes and for which period
- `reply: str | None` — a plain text reply when no query is needed

This model becomes Claude's `output_format` schema — it must respond in this exact shape.

### 3. Modify `agent/answer.py` — wire it all together

Update the `answer()` function:

- Import `SYSTEM_PROMPT` from `agent.prompts` and `SqlReply` from `agent.reply`.
- Replace the `ClaudeAgentOptions`:
  - Set `system_prompt=SYSTEM_PROMPT`.
  - Set `tools=[]` — no tools, Claude just thinks and replies.
  - Set `permission_mode="dontAsk"` — nothing to approve when there are no tools.
  - Set `setting_sources=[]` — don't load any settings files.
  - Set `max_budget_usd=0.50` — cap per question.
  - Set `output_format` to use `SqlReply`'s JSON schema.
- Create both an `Answer` and a `SqlReply` at the start.
- In the message loop, when you get a `ResultMessage`, parse the structured output into a
  `SqlReply` using `message.structured_output`.
- After the loop, format the final answer:
  - If `out.sql` is set, combine the explanation and the SQL in a code block as the text.
  - Otherwise, use `out.reply` as the text.
- Yield the final `turn`.

---

## Key concepts

### System prompts vs. tools

Day 1 gave Claude tools to discover information at runtime. Day 2 gives Claude everything it
needs **upfront** in the system prompt. This is faster (no tool calls), cheaper (fewer tokens
round-tripping), and more controlled (Claude can't wander off-topic).

### Structured output

Instead of parsing free text, you give Claude a JSON schema and it must respond in that shape.
This is set via `output_format` on `ClaudeAgentOptions`:

```python
output_format={"type": "json_schema", "schema": SqlReply.model_json_schema()}
```

The result comes back in `message.structured_output` as a dict you can unpack into your
Pydantic model.

### Guardrails through prompting

The rules in the system prompt are your first layer of safety:
- Only warehouse questions — no general chat
- Only listed tables and columns — prevents hallucinated schema
- Read-only SELECTs only — no data modification
- Admit when the data can't answer — no made-up numbers

---

## Test it

Save your files. The app hot-reloads.

Go to http://localhost:8501 and try:

- _"What were net sales for the web store in July 2026?"_ — should return SQL using
  `SUM(gross_sales_amount - discount_amount)` with a filter on the web store and July 2026.
- _"Which tables are in the warehouse?"_ — should answer from the docs with `reply`, no SQL.
- _"What's the weather today?"_ — should decline, saying it only handles warehouse questions.
- _"What's the profit by department?"_ — should say the data has no cost columns, so profit
  can't be computed.

Check that the SQL follows the query rules: net sales computed from gross minus discount (not
`net_sales_amount`), ISO weeks with `iso_year`, returns included, etc.

---

## If you get stuck

```bash
git diff origin/day-01..origin/day-02 -- agent/
```

Or grab the finished files:

```bash
git checkout origin/day-02 -- agent/answer.py agent/prompts.py agent/reply.py
```

---

## Key takeaways

- **Constrain, don't just empower.** Day 1 was "Claude can do anything." Day 2 is "Claude
  does one thing well." Real agents need boundaries.
- **Structured output > free text.** When you need to process Claude's reply programmatically,
  give it a schema.
- **System prompt as documentation.** Feeding the warehouse docs into the prompt means Claude
  always has the right context without tool calls.
- **The SQL doesn't run yet.** That's deliberate — you'll add execution on a later day. For
  now, focus on getting the SQL right.
