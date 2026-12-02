"""Unit tests for evaluation metrics (Recall@K, Precision@K, HitRate@K, MRR, p50/p95, Judge)."""

import math

from pydantic import BaseModel

from app.ai.evaluation import (
    JudgeVerdictSchema,
    LLMJudge,
    SourcePageTarget,
    aggregate_retrieval_metrics,
    compute_percentile,
    score_citation_page_correctness,
    score_refusal_accuracy,
    score_retrieval_item,
)


class StubJudgeLLM:
    @property
    def provider_name(self) -> str:
        return "stub"

    @property
    def model_name(self) -> str:
        return "stub-judge"

    async def complete_structured[M: BaseModel](
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[M],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> M:
        return response_model.model_validate(
            {
                "correctness_score": 0.92,  # snaps to 1.0 rubric anchor
                "faithfulness_score": 0.48,  # snaps to 0.5 rubric anchor
                "rationale": "Core facts match with minor wording extrapolation.",
            }
        )


def test_retrieval_metrics_single_and_multi_document_targets() -> None:
    expected = [
        SourcePageTarget("rfc8725_jwt_bcp.pdf", 7),
        SourcePageTarget("rfc9068_oauth_jwt.pdf", 8),
    ]
    retrieved = [
        SourcePageTarget("lewis_2020_rag.pdf", 3),
        SourcePageTarget("rfc8725_jwt_bcp.pdf", 7),  # rank 2 hit #1
        SourcePageTarget("rfc8725_jwt_bcp.pdf", 7),  # duplicate page in another chunk
        SourcePageTarget("karpukhin_2020_dpr.pdf", 1),
    ]

    scored = score_retrieval_item(expected_targets=expected, retrieved_pages=retrieved, k=4)

    # 1 of 2 distinct gold (doc, page) targets covered -> recall = 0.5
    assert math.isclose(scored.recall_at_k, 0.5)
    # 2 of 4 retrieved chunks came from relevant pages -> precision = 2/4 = 0.5
    assert math.isclose(scored.precision_at_k, 0.5)
    assert math.isclose(scored.hit_rate_at_k, 1.0)
    # First hit was at rank 2 -> RR = 0.5
    assert math.isclose(scored.reciprocal_rank, 0.5)

    agg = aggregate_retrieval_metrics([scored], [10.0, 20.0, 30.0, 40.0, 100.0], k=4)
    assert math.isclose(agg.mrr, 0.5)
    assert math.isclose(agg.latency_p50_ms, 30.0)
    assert agg.latency_p95_ms > 80.0


def test_citation_page_correctness_and_refusal_accuracy() -> None:
    gold = [SourcePageTarget("lewis_2020_rag.pdf", 6)]
    cited = [
        SourcePageTarget("lewis_2020_rag.pdf", 6),
        SourcePageTarget("lewis_2020_rag.pdf", 9),
    ]
    assert math.isclose(
        score_citation_page_correctness(expected_targets=gold, cited_targets=cited),
        0.5,
    )

    refusal_acc = score_refusal_accuracy(
        unanswerable_outcomes=[
            (True, 0),   # valid refusal
            (True, 1),   # invalid: refused with fabricated citation
            (False, 1),  # invalid: answered unanswerable question
            (True, 0),   # valid refusal
        ]
    )
    assert math.isclose(refusal_acc, 0.5)
    assert compute_percentile([], 95.0) == 0.0


async def test_llm_judge_snaps_scores_to_documented_rubric_anchors() -> None:
    judge = LLMJudge(StubJudgeLLM())
    verdict: JudgeVerdictSchema = await judge.evaluate_answer(
        question="What is DPR?",
        expected_answer="Dense Passage Retriever.",
        system_answer="DPR is a dense dual-encoder passage retriever.",
        retrieved_passages=["Dense Passage Retriever uses a dual-encoder framework."],
    )
    assert verdict.correctness_score == 1.0
    assert verdict.faithfulness_score == 0.5
