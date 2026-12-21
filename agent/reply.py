"""The structured shape Claude must answer in."""

from pydantic import BaseModel, Field


class SqlReply(BaseModel):
    """Either a SQL query with a one-sentence explanation, or a plain reply."""

    sql: str | None = Field(None, description="The read-only SQL query that answers the question.")
    explanation: str | None = Field(
        None, description="One sentence on what the query computes and for which period."
    )
    reply: str | None = Field(None, description="A plain text reply when no query is needed.")
