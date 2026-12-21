"""The one way in: every question, from the chat or the command line, goes through run_agent."""

import asyncio
import json
import sys
from collections.abc import AsyncIterator

from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher, ResultMessage, query

from agent import db, session
from agent.guards import check_question, check_sql, log_decision, mask_rows
from agent.prompts import REPORT_WRITER_PROMPT, SYSTEM_PROMPT
from agent.tools import SERVER, warehouse_server
from app.contract import Answer, Usage
from app.steps import record_steps

REFUSAL = (
    "I can only help with questions about the sales data. I can only read it, never change it, and I don't share "
    "customers' personal details."
)
REPORT_WRITER = AgentDefinition(
    description="Writes a short sales report for a manager. Give it the question, the period and the exact rows.",
    prompt=REPORT_WRITER_PROMPT,
    tools=[],
)


async def deny_unsafe_sql(input_data, tool_use_id, context):
    """Refuse a run_query call before it runs unless its SQL passes the SQL guard."""
    sql = input_data["tool_input"].get("sql", "")
    reason = check_sql(sql)
    log_decision("sql", sql, reason)
    if reason is None:
        return {}
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": f"Refused: {reason}",
    }}


def masking_hook(turn: Answer):
    """Build a PostToolUse hook that masks personal data in a tool's output before Claude reads it."""

    async def mask_output(input_data, tool_use_id, context):
        response = input_data["tool_response"]
        text = response[0]["text"] if isinstance(response, list) else str(response)
        summary, _, body = text.partition("\n")
        if summary.startswith("Error"):
            return {}
        payload = json.loads(body)
        if input_data["tool_name"].endswith("sample_values"):
            # Values come back as {"value", "row_count", ...}; mask them under the column's own name.
            column = payload["column"].lower()
            values, masked = mask_rows([{column: v["value"]} for v in payload["values"]])
            for original, clean in zip(payload["values"], values):
                original["value"] = clean[column]
        else:
            payload["rows"], masked = mask_rows(payload["rows"])
            if turn.rows:
                turn.rows, _ = mask_rows(turn.rows)
        if not masked:
            return {}
        text = f"{summary}, {masked} personal values masked\n{json.dumps(payload, indent=1, default=str)}"
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": [{"type": "text", "text": text}]}}

    return mask_output


async def run_agent(question: str, chat_id: str, user: str) -> AsyncIterator[Answer]:
    """Guard, answer and mask one question, yielding the answer as it grows."""
    turn = Answer()
    refused, check_cost = await check_question(question)
    log_decision("question", question, refused)
    if refused:
        turn.blocked, turn.text, turn.usage = refused, REFUSAL, Usage(cost_usd=check_cost)
        yield turn
        return

    loaded_at = await asyncio.to_thread(db.last_loaded_at)
    try:
        resume, before, notice = session.lookup(chat_id, user, loaded_at)
    except session.NotOwner:
        turn.blocked, turn.text = "chat not found", "There is no chat with that id. Start a new chat to ask your question."
        yield turn
        return

    def on_query(sql: str, rows: list[dict]) -> None:
        # The chat's SQL panel and data table show the last query that answers the question.
        turn.sql, turn.rows = sql, rows

    tool = f"mcp__{SERVER}__"
    # In dontAsk mode only the warehouse tools and the report writer can run: no files, no shell, no web.
    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        tools=["Agent"],
        mcp_servers={SERVER: warehouse_server(on_query, turn)},
        agents={"report-writer": REPORT_WRITER},
        allowed_tools=["Agent", f"{tool}*"],
        permission_mode="dontAsk",
        hooks={
            "PreToolUse": [HookMatcher(matcher=f"{tool}run_query", hooks=[deny_unsafe_sql])],
            "PostToolUse": [HookMatcher(matcher=f"{tool}run_query|{tool}sample_values", hooks=[masking_hook(turn)])],
        },
        setting_sources=[],
        # Claude Code runs subagents in the background by default; then the main agent gets a launch notice
        # instead of the report and writes its own.
        env={"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"},
        resume=resume,
        max_turns=20,
        max_budget_usd=0.50,
    )
    async for message in query(prompt=question, options=options):
        record_steps(turn, message)
        if isinstance(message, ResultMessage):
            spent = message.total_cost_usd or 0.0
            session.save(chat_id, user, loaded_at, message.session_id, spent)
            text = message.result or f"Stopped before an answer: {message.subtype}."
            turn.text = f"_{notice}_\n\n{text}" if notice else text
            # The SDK reports the session's running cost, so this answer's cost is the rise since the last save.
            turn.usage = Usage(cost_usd=spent - before + check_cost)
        yield turn


async def ask_once(question: str) -> None:
    """Answer one question on the command line, with its step count and cost."""
    last = Answer()
    async for last in run_agent(question, "command-line", "command-line"):
        pass
    print(last.text)
    if last.chart:
        print(f"\n[{last.chart.type} chart of {last.chart.y[0]} by {last.chart.x}]")
    if last.usage:
        print(f"\n{len(last.steps)} steps · ${last.usage.cost_usd:.3f}")


if __name__ == "__main__":
    asyncio.run(ask_once(" ".join(sys.argv[1:]) or "What were net sales by region on 1-5 October 2026?"))
