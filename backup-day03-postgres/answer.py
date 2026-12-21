"""Answer one question from the chat: Claude writes the SQL, our code runs it, and Claude answers from the rows."""

import json
from collections.abc import AsyncIterator

import psycopg
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from agent import db
from agent.prompts import SYSTEM_PROMPT
from agent.reply import SqlReply
from app.contract import Answer, Usage
from app.steps import record_steps

RETRIES = 3


async def answer(question: str, chat_id: str, user: str) -> AsyncIterator[Answer]:
    """Yield the answer as it grows; the UI redraws on every yield."""
    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        tools=[],
        permission_mode="dontAsk",
        setting_sources=[],
        max_budget_usd=0.50,
        output_format={"type": "json_schema", "schema": SqlReply.model_json_schema()},
    )
    turn = Answer()
    prompt, session_id = question, None
    for _ in range(1 + RETRIES):
        # Each retry resumes the same session, so Claude sees its own reply and what went wrong.
        options.resume, out = session_id, SqlReply()
        async for message in query(prompt=prompt, options=options):
            record_steps(turn, message)
            if isinstance(message, ResultMessage):
                session_id = message.session_id
                turn.usage = Usage(cost_usd=message.total_cost_usd)
                out = SqlReply(**(message.structured_output or {}))
            yield turn

        if not out.sql:
            turn.text = out.reply or "No answer came back. Ask again."
            break
        try:
            rows = db.run(out.sql)
        except psycopg.Error as error:
            problem = str(error).strip().splitlines()[0]
            prompt = f"The query failed with this error: {problem}. Fix the SQL and reply again in the same format."
            continue

        turn.sql, turn.rows = out.sql, rows
        options.output_format, options.resume = None, session_id
        prompt = f"The query returned these rows:\n{json.dumps(rows)}\nAnswer in one to three sentences, using only these numbers."
        async for message in query(prompt=prompt, options=options):
            record_steps(turn, message)
            if isinstance(message, ResultMessage):
                turn.text = message.result
                turn.usage = Usage(cost_usd=message.total_cost_usd)
            yield turn
        break
    else:
        turn.text = f"I couldn't get a query that works: {problem}."
    yield turn
