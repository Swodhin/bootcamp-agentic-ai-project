"""Answer one question from the chat: Claude explores and queries the warehouse through its own tools."""

from collections.abc import AsyncIterator

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from agent.prompts import SYSTEM_PROMPT
from agent.tools import warehouse_server
from app.contract import Answer, Usage
from app.steps import record_steps


async def answer(question: str, chat_id: str, user: str) -> AsyncIterator[Answer]:
    """Yield the answer as it grows; the UI redraws on every yield."""
    turn = Answer()

    def on_query(sql: str, rows: list[dict]) -> None:
        # The chat's SQL panel and data table show the last query Claude ran.
        turn.sql, turn.rows = sql, rows

    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        mcp_servers={"warehouse": warehouse_server(on_query)},
        tools=[],  # no built-in tools: no files, no shell, no web
        allowed_tools=["mcp__warehouse__*"],  # only our three warehouse tools
        permission_mode="dontAsk",  # anything not allowed above is refused, never asked about
        setting_sources=[],
        max_budget_usd=0.50,
        max_turns=15,
    )
    async for message in query(prompt=question, options=options):
        record_steps(turn, message)
        if isinstance(message, ResultMessage):
            turn.text = message.result or "No answer came back. Ask again."
            turn.usage = Usage(cost_usd=message.total_cost_usd or 0.0)
        yield turn
