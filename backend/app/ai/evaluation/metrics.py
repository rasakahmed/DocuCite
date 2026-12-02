"""Pure evaluation metrics for RAG retrieval, grounded citations, refusals, and latency."""

import math
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class SourcePageTarget:
    """Ground-truth or predicted (document_name, 1-based page_number) reference."""

    document: str
    page: int


@dataclass(frozen=True)
class RetrievalItemMetrics:
    """Per-question retrieval metrics evaluated at cutoff K."""

    recall_at_k: float
    precision_at_k: float
    hit_rate_at_k: float
    reciprocal_rank: float


@dataclass(frozen=True)
class AggregateRetrievalMetrics:
    """Dataset-level mean retrieval metrics and latency percentiles."""

    k: int
    evaluated_count: int
    recall_at_k: float
    precision_at_k: float
    hit_rate_at_k: float
    mrr: float
    latency_p50_ms: float
    latency_p95_ms: float


def compute_percentile(values: Sequence[float], percentile: float) -> float:
    """Compute linear-interpolated percentile (e.g. 50.0 for p50, 95.0 for p95)."""
    if not values:
        return 0.0
    if percentile <= 0.0:
        return float(min(values))
    if percentile >= 100.0:
        return float(max(values))

    sorted_vals = sorted(float(v) for v in values)
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]

    pos = (percentile / 100.0) * (n - 1)
    lower_idx = math.floor(pos)
    upper_idx = math.ceil(pos)
    if lower_idx == upper_idx:
        return sorted_vals[lower_idx]
    weight = pos - lower_idx
    return sorted_vals[lower_idx] * (1.0 - weight) + sorted_vals[upper_idx] * weight


def score_retrieval_item(
    *,
    expected_targets: Sequence[SourcePageTarget],
    retrieved_pages: Sequence[SourcePageTarget],
    k: int,
) -> RetrievalItemMetrics:
    """Score Recall@K, Precision@K, Hit Rate@K, and RR@K for one answerable question."""
    if k < 1:
        raise ValueError("k must be >= 1.")
    if not expected_targets:
        raise ValueError("score_retrieval_item requires at least one expected target.")

    gold_set = {(t.document.lower(), t.page) for t in expected_targets}
    top_k = list(retrieved_pages[:k])

    matched_gold: set[tuple[str, int]] = set()
    relevant_chunks_count = 0
    first_hit_rank: int | None = None

    for rank, candidate in enumerate(top_k, start=1):
        key = (candidate.document.lower(), candidate.page)
        if key in gold_set:
            matched_gold.add(key)
            relevant_chunks_count += 1
            if first_hit_rank is None:
                first_hit_rank = rank

    recall = len(matched_gold) / len(gold_set)
    precision = relevant_chunks_count / k
    hit_rate = 1.0 if first_hit_rank is not None else 0.0
    rr = (1.0 / first_hit_rank) if first_hit_rank is not None else 0.0

    return RetrievalItemMetrics(
        recall_at_k=recall,
        precision_at_k=precision,
        hit_rate_at_k=hit_rate,
        reciprocal_rank=rr,
    )


def aggregate_retrieval_metrics(
    items: Sequence[RetrievalItemMetrics],
    latencies_ms: Sequence[float],
    *,
    k: int,
) -> AggregateRetrievalMetrics:
    """Average per-question retrieval scores and compute p50/p95 retrieval latency."""
    count = len(items)
    if count == 0:
        return AggregateRetrievalMetrics(
            k=k,
            evaluated_count=0,
            recall_at_k=0.0,
            precision_at_k=0.0,
            hit_rate_at_k=0.0,
            mrr=0.0,
            latency_p50_ms=compute_percentile(latencies_ms, 50.0),
            latency_p95_ms=compute_percentile(latencies_ms, 95.0),
        )

    return AggregateRetrievalMetrics(
        k=k,
        evaluated_count=count,
        recall_at_k=sum(x.recall_at_k for x in items) / count,
        precision_at_k=sum(x.precision_at_k for x in items) / count,
        hit_rate_at_k=sum(x.hit_rate_at_k for x in items) / count,
        mrr=sum(x.reciprocal_rank for x in items) / count,
        latency_p50_ms=compute_percentile(latencies_ms, 50.0),
        latency_p95_ms=compute_percentile(latencies_ms, 95.0),
    )


def score_citation_page_correctness(
    *,
    expected_targets: Sequence[SourcePageTarget],
    cited_targets: Sequence[SourcePageTarget],
) -> float:
    """Fraction of emitted citations whose (document, page) matches an expected support page."""
    if not cited_targets:
        return 0.0
    gold_set = {(t.document.lower(), t.page) for t in expected_targets}
    hits = sum(1 for c in cited_targets if (c.document.lower(), c.page) in gold_set)
    return hits / len(cited_targets)


def score_refusal_accuracy(
    *,
    unanswerable_outcomes: Sequence[tuple[bool, int]],
) -> float:
    """Fraction of unanswerable questions that returned is_refusal=True and 0 citations."""
    if not unanswerable_outcomes:
        return 0.0
    correct = sum(
        1
        for is_refusal, citation_count in unanswerable_outcomes
        if is_refusal and citation_count == 0
    )
    return correct / len(unanswerable_outcomes)
