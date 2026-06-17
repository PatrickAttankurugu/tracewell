"""Unit tests for the similarity math + TF-IDF fallback."""
from backend.services.similarity import cosine, cosine_dense, tfidf_vectors


def test_cosine_dense_identical():
    assert cosine_dense([1, 2, 3], [1, 2, 3]) == 1.0


def test_cosine_dense_orthogonal():
    assert cosine_dense([1, 0], [0, 1]) == 0.0


def test_tfidf_similar_docs_rank_higher():
    docs = {
        "a": "structuring cash deposits below threshold nigeria",
        "b": "structuring cash deposits below reporting threshold",
        "c": "clean low risk teacher normal salary",
    }
    vecs = tfidf_vectors(docs)
    sim_ab = cosine(vecs["a"], vecs["b"])
    sim_ac = cosine(vecs["a"], vecs["c"])
    assert sim_ab > sim_ac
    assert sim_ab > 0


def test_tfidf_empty_safe():
    vecs = tfidf_vectors({"a": "", "b": "something"})
    assert cosine(vecs["a"], vecs["b"]) == 0.0
