"""Integration test verifying real CPU SentenceTransformer embeddings (all-MiniLM-L6-v2)."""

import math

from app.ai.embeddings.embedder import SentenceTransformerEmbedder


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


async def test_sentence_transformer_embedder_produces_normalized_384d_vectors() -> None:
    embedder = SentenceTransformerEmbedder(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        dimension=384,
        batch_size=8,
    )
    vectors = await embedder.embed_texts(
        [
            "Gradient descent optimizes neural network parameters during training.",
            "Backpropagation computes gradients to train deep learning models.",
            "Fresh basil and mozzarella are classic ingredients in margherita pizza.",
        ]
    )

    assert len(vectors) == 3
    for vec in vectors:
        assert len(vec) == 384
        norm = math.sqrt(sum(v * v for v in vec))
        assert math.isclose(norm, 1.0, rel_tol=1e-3)

    related_sim = _dot(vectors[0], vectors[1])
    unrelated_sim = _dot(vectors[0], vectors[2])
    assert related_sim > unrelated_sim + 0.25
