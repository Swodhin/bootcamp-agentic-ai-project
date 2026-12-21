"""Answer one question from the chat through run_agent, the same way in as every other caller."""

from collections.abc import AsyncIterator

from agent.run_agent import run_agent
from app.contract import Answer


async def answer(question: str, chat_id: str, user: str) -> AsyncIterator[Answer]:
    """Yield the answer as it grows; the UI redraws on every yield."""
    async for turn in run_agent(question, chat_id, user):
        yield turn
