"""Multi-turn follow-up query rewriter producing standalone retrieval queries."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from app.ai.generation.llm_client import LLMProvider
from app.ai.generation.prompts import (
    QUERY_REWRITE_SYSTEM_PROMPT,
    build_query_rewrite_user_prompt,
)


class RewrittenQuerySchema(BaseModel):
    """Structured JSON schema returned by the query rewrite call."""

    standalone_query: str = Field(min_length=1, max_length=1000)


class QueryRewriter:
    """Rewrites follow-up questions into self-contained retrieval queries."""

    def __init__(self, llm: LLMProvider) -> None:
        self._llm = llm

    async def rewrite(
        self,
        *,
        latest_question: str,
        recent_turns: Sequence[tuple[str, str]],
    ) -> str:
        """Return standalone retrieval query; skips LLM call when conversation has no history."""
        cleaned = latest_question.strip()
        if not cleaned:
            raise ValueError("Question must not be empty.")
        if not recent_turns:
            return cleaned

        user_prompt = build_query_rewrite_user_prompt(
            recent_turns=recent_turns,
            latest_question=cleaned,
        )
        result = await self._llm.complete_structured(
            system_prompt=QUERY_REWRITE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=RewrittenQuerySchema,
            temperature=0.0,
            max_tokens=192,
        )
        rewritten = result.standalone_query.strip()
        return rewritten if rewritten else cleaned
