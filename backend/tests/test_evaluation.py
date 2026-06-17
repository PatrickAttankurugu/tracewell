"""Unit tests for the classification-metrics computation."""
from backend.services.evaluation import compute_classification_metrics


def test_perfect_detection():
    samples = [
        ({"structuring"}, {"structuring"}),
        ({"layering"}, {"layering"}),
        (set(), set()),
    ]
    m = compute_classification_metrics(samples)
    assert m["per_class"]["structuring"]["precision"] == 1.0
    assert m["per_class"]["structuring"]["recall"] == 1.0
    assert m["per_class"]["structuring"]["f1"] == 1.0
    assert m["macro"]["f1"] == 1.0


def test_false_positive_lowers_precision():
    # Predicted structuring on a clean case -> FP.
    samples = [
        ({"structuring"}, {"structuring"}),
        (set(), {"structuring"}),
    ]
    m = compute_classification_metrics(samples)
    s = m["per_class"]["structuring"]
    assert s["tp"] == 1 and s["fp"] == 1
    assert s["precision"] == 0.5
    assert s["recall"] == 1.0


def test_false_negative_lowers_recall():
    # Missed a real layering case -> FN.
    samples = [
        ({"layering"}, set()),
        ({"layering"}, {"layering"}),
    ]
    m = compute_classification_metrics(samples)
    s = m["per_class"]["layering"]
    assert s["tp"] == 1 and s["fn"] == 1
    assert s["recall"] == 0.5


def test_support_counts_positives_only():
    samples = [
        ({"round_tripping"}, {"round_tripping"}),
        (set(), set()),
        (set(), set()),
    ]
    m = compute_classification_metrics(samples)
    assert m["per_class"]["round_tripping"]["support"] == 1
    assert m["sample_count"] == 3


def test_empty_samples_safe():
    m = compute_classification_metrics([])
    assert m["macro"]["f1"] == 0.0
    assert m["sample_count"] == 0
