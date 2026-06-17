"""Model-evaluation service for the typology-detection engine.

The seeded scenarios carry ground-truth labels (each alert records the scenario it
was generated from). This service runs the deterministic detection engine over each
labeled customer's transactions and scores it against ground truth — producing the
precision/recall/F1 and confusion counts a senior ML engineer is expected to track,
rather than shipping a detector with no measured quality.
"""
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.network import NetworkAnalysisAgent
from backend.models.alert import Alert
from backend.models.transaction import Transaction

# The network typology classes we evaluate (the detector's output space).
TYPOLOGY_CLASSES = [
    "structuring", "layering", "round_tripping", "rapid_movement",
    "velocity_anomaly", "high_risk_jurisdiction",
]

# Map a seed scenario to the network typology it is expected to exhibit.
# Scenarios with no network-typology ground truth (clean / screening-only) map to
# the empty set and act as negative examples.
SCENARIO_TO_TYPOLOGY = {
    "structuring": {"structuring"},
    "layering": {"layering"},
    "round_tripping": {"round_tripping"},
    "rapid_movement": {"rapid_movement"},
    "high_risk_jurisdiction": {"high_risk_jurisdiction"},
    "clean": set(),
    "pep_associate": set(),
    "sanctions_match": set(),
}


def compute_classification_metrics(
    samples: Iterable[tuple[set[str], set[str]]],
    classes: list[str] = TYPOLOGY_CLASSES,
) -> dict:
    """Compute per-class and macro/micro precision/recall/F1 from (expected, predicted)
    label-set pairs. Pure function — no I/O — so it is unit-testable in isolation."""
    samples = list(samples)
    per_class = {}
    micro_tp = micro_fp = micro_fn = 0

    for cls in classes:
        tp = sum(1 for exp, pred in samples if cls in exp and cls in pred)
        fp = sum(1 for exp, pred in samples if cls not in exp and cls in pred)
        fn = sum(1 for exp, pred in samples if cls in exp and cls not in pred)
        tn = sum(1 for exp, pred in samples if cls not in exp and cls not in pred)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        per_class[cls] = {
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "f1": round(f1, 3),
            "support": tp + fn,
        }
        micro_tp += tp
        micro_fp += fp
        micro_fn += fn

    evaluated = [c for c in classes if per_class[c]["support"] > 0]
    macro_precision = sum(per_class[c]["precision"] for c in evaluated) / len(evaluated) if evaluated else 0.0
    macro_recall = sum(per_class[c]["recall"] for c in evaluated) / len(evaluated) if evaluated else 0.0
    macro_f1 = sum(per_class[c]["f1"] for c in evaluated) / len(evaluated) if evaluated else 0.0
    micro_precision = micro_tp / (micro_tp + micro_fp) if (micro_tp + micro_fp) else 0.0
    micro_recall = micro_tp / (micro_tp + micro_fn) if (micro_tp + micro_fn) else 0.0
    micro_f1 = (2 * micro_precision * micro_recall / (micro_precision + micro_recall)) if (micro_precision + micro_recall) else 0.0

    return {
        "per_class": per_class,
        "macro": {
            "precision": round(macro_precision, 3),
            "recall": round(macro_recall, 3),
            "f1": round(macro_f1, 3),
        },
        "micro": {
            "precision": round(micro_precision, 3),
            "recall": round(micro_recall, 3),
            "f1": round(micro_f1, 3),
        },
        "sample_count": len(samples),
    }


def _serialize_txn(t: Transaction) -> dict:
    return {
        "amount": t.amount,
        "currency": t.currency,
        "direction": t.direction,
        "counterparty_name": t.counterparty_name,
        "counterparty_country": t.counterparty_country,
        "transaction_date": t.transaction_date.isoformat() if t.transaction_date else "",
    }


async def evaluate_detection_engine(db: AsyncSession) -> dict:
    """Run the detection engine over every labeled customer and score against ground truth."""
    # Ground truth: customer_id -> expected typology set (via the alert's recorded scenario)
    alerts = (await db.execute(select(Alert))).scalars().all()
    ground_truth: dict[str, set[str]] = {}
    for a in alerts:
        scenario = (a.raw_data or {}).get("scenario")
        if scenario in SCENARIO_TO_TYPOLOGY:
            ground_truth[str(a.customer_id)] = SCENARIO_TO_TYPOLOGY[scenario]

    agent = NetworkAnalysisAgent()
    samples: list[tuple[set[str], set[str]]] = []
    case_results = []

    for customer_id, expected in ground_truth.items():
        txns = (await db.execute(
            select(Transaction).where(Transaction.customer_id == customer_id)
        )).scalars().all()
        txn_dicts = [_serialize_txn(t) for t in txns]

        predicted: set[str] = set()
        if txn_dicts:
            # _detect_layering needs the transaction graph; build it once.
            graph = agent._build_graph({"id": customer_id, "name": ""}, txn_dicts)
            results = [
                agent._detect_structuring(txn_dicts),
                agent._detect_layering(txn_dicts, graph),
                agent._detect_round_tripping(txn_dicts),
                agent._detect_rapid_movement(txn_dicts),
                agent._detect_velocity_anomaly(txn_dicts),
                agent._detect_high_risk_jurisdictions(txn_dicts),
            ]
            for res in results:
                if res.get("detected"):
                    predicted.add(res["typology"])

        samples.append((expected, predicted))
        # "Caught" = for a labeled positive, the expected typology was detected;
        # for a negative (clean/screening-only), nothing was flagged.
        caught = expected.issubset(predicted) if expected else (len(predicted) == 0)
        case_results.append({
            "customer_id": customer_id,
            "expected": sorted(expected),
            "predicted": sorted(predicted),
            "caught": caught,
        })

    metrics = compute_classification_metrics(samples)
    metrics["cases_evaluated"] = len(samples)
    metrics["case_results"] = case_results
    return metrics
