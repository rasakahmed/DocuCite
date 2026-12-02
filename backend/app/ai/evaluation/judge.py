"""Fixed-rubric LLM-as-judge evaluator for answer correctness and faithfulness."""

from collections.abc import Sequence
from html import escape as xml_escape

from pydantic import BaseModel, Field, field_validator

from app.ai.generation.llm_client import LLMProvider

JUDGE_RUBRIC_VERSION = "docucite-rubric-v1.0"

JUDGE_SYSTEM_PROMPT = (
    "You are an impartial, strict evaluation judge scoring a "
    "Retrieval-Augmented Generation (RAG) system.\n\n"
    "Score the system answer on TWO independent criteria using ONLY "
    "the discrete values 0.0, 0.5, or 1.0:\n\n"
    "1. correctness_score (0.0 | 0.5 | 1.0) — Compared against <expected_answer>:\n"
    "   - 1.0: Accurately states all key facts/numbers in <expected_answer> "
    "with no contradictions.\n"
    "   - 0.5: Partially accurate (e.g. captures part of a multi-part answer) "
    "with zero fabricated facts.\n"
    "   - 0.0: Factually wrong, contradicts <expected_answer>, or falsely "
    "refuses an answerable question.\n\n"
    "2. faithfulness_score (0.0 | 0.5 | 1.0) — Compared strictly against "
    "<retrieved_context>:\n"
    "   - 1.0: Every factual claim in <system_answer> is directly supported by "
    "<retrieved_context> (or <system_answer> properly refused when "
    "<retrieved_context> lacked evidence).\n"
    "   - 0.5: Minor wording extrapolation beyond literal text, but no "
    "unsupported claims or invented numbers.\n"
    "   - 0.0: Contains any hallucinated claim, number, or statement absent "
    "from <retrieved_context>.\n\n"
    "Ignore style or verbosity; judge factual substance only.\n"
    "Return ONLY valid JSON:\n"
    "{\n"
    '  "correctness_score": 0.0 | 0.5 | 1.0,\n'
    '  "faithfulness_score": 0.0 | 0.5 | 1.0,\n'
    '  "rationale": "1-2 sentence explanation referencing the rubric"\n'
    "}"
)

JUDGE_DOCUMENTED_LIMITATIONS: tuple[str, ...] = (
    "Self-preference bias: When the judge uses the same LLM family as the "
    "generator, it can slightly favor its own phrasing.",
    "Discrete 3-point scale (0.0 / 0.5 / 1.0): Improves grading stability at "
    "temperature=0.0 but compresses fine-grained partial answers into 0.5.",
    "Reference phrasing sensitivity: Valid alternative phrasings not anticipated "
    "in expected_answer require semantic entailment judgment by the LLM.",
    "API non-determinism: Hosted inference endpoints do not guarantee bitwise "
    "determinism across hardware batches even at temperature=0.0.",
)


class JudgeVerdictSchema(BaseModel):
    """Structured JSON verdict emitted by LLMJudge."""

    correctness_score: float = Field(ge=0.0, le=1.0)
    faithfulness_score: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=1, max_length=1000)

    @field_validator("correctness_score", "faithfulness_score", mode="after")
    @classmethod
    def snap_to_rubric_anchor(cls, value: float) -> float:
        """Snap float to nearest rubric anchor {0.0, 0.5, 1.0}."""
        anchors = (0.0, 0.5, 1.0)
        return min(anchors, key=lambda anchor: abs(anchor - value))


class LLMJudge:
    """Evaluates answer correctness and context faithfulness under JUDGE_RUBRIC_VERSION."""

    def __init__(self, llm: LLMProvider) -> None:
        self._llm = llm

    async def evaluate_answer(
        self,
        *,
        question: str,
        expected_answer: str,
        system_answer: str,
        retrieved_passages: Sequence[str],
    ) -> JudgeVerdictSchema:
        rendered_ctx = "\n---\n".join(xml_escape(p, quote=False) for p in retrieved_passages)
        user_prompt = (
            f"<question>{xml_escape(question, quote=False)}</question>\n\n"
            f"<expected_answer>{xml_escape(expected_answer, quote=False)}</expected_answer>\n\n"
            f"<retrieved_context>\n{rendered_ctx}\n</retrieved_context>\n\n"
            f"<system_answer>{xml_escape(system_answer, quote=False)}</system_answer>"
        )
        return await self._llm.complete_structured(
            system_prompt=JUDGE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=JudgeVerdictSchema,
            temperature=0.0,
            max_tokens=256,
        )
