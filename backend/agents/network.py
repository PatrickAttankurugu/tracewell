import logging
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.prompts import NETWORK_ANALYSIS_PROMPT
from backend.services.tracing import tool

logger = logging.getLogger(__name__)

# Reporting thresholds per currency. A currency with no entry is not checked for
# structuring: applying the USD figure to every other currency would be wrong.
STRUCTURING_THRESHOLD_NGN = 5_000_000  # NGN 5M reporting threshold
STRUCTURING_THRESHOLD_USD = 10_000     # USD 10K BSA threshold
REPORTING_THRESHOLDS = {"NGN": STRUCTURING_THRESHOLD_NGN, "USD": STRUCTURING_THRESHOLD_USD}
STRUCTURING_WINDOW_DAYS = 3
STRUCTURING_MIN_COUNT = 3

# Pass-through and round trips: an amount sent on, or sent back, nearly whole. The two
# amounts may differ by at most this share (fees, or a small cut kept back). Measured on
# 2,000 random ordinary accounts from the demo seeder (docs/EVAL.md): at 10% some
# detector fired on 14.8% of them, at 5% on 8.3%, at 2% on 3.3% but two real layering
# and round-tripping cases were then missed. The largest gap in any case is 3.3%.
PASS_THROUGH_TOLERANCE = 0.05
# Rapid movement: funds in and out within short period
RAPID_MOVEMENT_HOURS = 48
# Layering: at least this many matched hops, each completed inside this window. Layered
# funds can rest for days between hops, so the window is ten days; what separates a hop
# from ordinary trade is that the amount passes on nearly whole.
LAYERING_HOP_HOURS = 240
LAYERING_MIN_HOPS = 2

# Funnel account: many senders in a short window, then one sweep out.
FUNNEL_MIN_SENDERS = 8
FUNNEL_WINDOW_DAYS = 7
FUNNEL_SWEEP_DAYS = 3
FUNNEL_SWEEP_SHARE = 0.8

# Points each detected typology adds to the rule-based risk score (capped in total).
# The risk scorer reads these, so the explanation it prints matches the arithmetic.
TYPOLOGY_POINTS = {
    "structuring": 25, "layering": 30, "rapid_movement": 20, "round_tripping": 25,
    "funnel_account": 25, "velocity_anomaly": 15, "high_risk_jurisdiction": 20,
}
NETWORK_POINTS_CAP = 60

# Transactions listed in an LLM prompt. More than this is summarised by the detectors.
MAX_PROMPT_TRANSACTIONS = 60

# Round-tripping: funds returning to origin
ROUND_TRIP_WINDOW_DAYS = 30

# Velocity: unusual number of transactions
VELOCITY_WINDOW_DAYS = 7
VELOCITY_THRESHOLD = 15


def _detector_view(result: dict) -> dict:
    return {"detected": result.get("detected"), "evidence_items": len(result.get("evidence", []))}


class NetworkAnalysisAgent(BaseAgent):
    def __init__(self):
        super().__init__("NetworkAnalysisAgent", NETWORK_ANALYSIS_PROMPT)

    async def analyze(
        self,
        customer_data: dict,
        alert_data: dict,
        transactions: list[dict],
    ) -> dict[str, Any]:
        """Analyze transaction network for suspicious patterns."""
        typologies = []
        graph_data = {"nodes": [], "edges": []}
        risk_score_contribution = 0

        if transactions:
            # Build transaction graph
            graph_data = self._build_graph(customer_data, transactions)

            for result in (
                self._detect_structuring(transactions),
                self._detect_layering(transactions, graph_data),
                self._detect_rapid_movement(transactions),
                self._detect_round_tripping(transactions),
                self._detect_funnel_account(transactions),
                self._detect_velocity_anomaly(transactions),
                self._detect_high_risk_jurisdictions(transactions),
            ):
                if result["detected"]:
                    result["score_points"] = TYPOLOGY_POINTS[result["typology"]]
                    typologies.append(result)
                    risk_score_contribution += result["score_points"]

        uncapped = risk_score_contribution
        risk_score_contribution = min(risk_score_contribution, NETWORK_POINTS_CAP)
        # Use LLM for deeper analysis if available
        llm_analysis = {}
        if transactions:
            llm_analysis = await self._llm_analyze(
                customer_data, alert_data, transactions, typologies
            )

        return {
            "agent": "network_analysis",
            "typologies_detected": typologies,
            "typology_count": len(typologies),
            "graph": graph_data,
            "network_stats": self._compute_network_stats(transactions, graph_data),
            "risk_score_contribution": risk_score_contribution,
            "risk_score_uncapped": uncapped,
            "llm_analysis": llm_analysis,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    @tool(
        "graph.build",
        args=lambda customer_data, transactions: {"transactions": len(transactions)},
        result=lambda r: {"nodes": len(r["nodes"]), "edges": len(r["edges"])},
    )
    def _build_graph(self, customer_data: dict, transactions: list[dict]) -> dict:
        """Build a transaction network graph."""
        nodes = {}
        edges = []

        # Central customer node
        customer_id = customer_data.get("id", "unknown")
        nodes[customer_id] = {
            "id": customer_id,
            "label": customer_data.get("name", "Subject"),
            "type": "subject",
            "risk_rating": customer_data.get("risk_rating", "unrated"),
            "transaction_count": len(transactions),
            "total_volume": sum(t.get("amount", 0) for t in transactions),
        }

        # Build counterparty nodes and edges
        for txn in transactions:
            cp_name = txn.get("counterparty_name") or "Unknown"
            cp_id = txn.get("counterparty_id") or f"ext_{cp_name.lower().replace(' ', '_')}"
            cp_country = txn.get("counterparty_country", "")

            if cp_id not in nodes:
                nodes[cp_id] = {
                    "id": cp_id,
                    "label": cp_name,
                    "type": "counterparty",
                    "country": cp_country,
                    "bank": txn.get("counterparty_bank", ""),
                    "transaction_count": 0,
                    "total_volume": 0,
                }
            nodes[cp_id]["transaction_count"] += 1
            nodes[cp_id]["total_volume"] += txn.get("amount", 0)

            direction = txn.get("direction", "outbound")
            source = customer_id if direction == "outbound" else cp_id
            target = cp_id if direction == "outbound" else customer_id

            edges.append({
                "source": source,
                "target": target,
                "amount": txn.get("amount", 0),
                "currency": txn.get("currency", "NGN"),
                "date": txn.get("transaction_date", ""),
                "type": txn.get("transaction_type", ""),
                "reference": txn.get("reference", ""),
            })

        return {
            "nodes": list(nodes.values()),
            "edges": edges,
        }

    @tool("typology.structuring", args=lambda transactions: {"transactions": len(transactions)}, result=_detector_view)
    def _detect_structuring(self, transactions: list[dict]) -> dict:
        """Structuring: one party splitting an amount into several transactions just
        below a reporting threshold.

        Sub-threshold transactions only count together when they share a direction, a
        currency and a party: cash (which has no counterparty) or the same named
        counterparty. Three different buyers each paying a dealer 9,000 once is ordinary
        trade, not one party splitting an amount.
        """
        evidence = []
        groups: dict[tuple, list[dict]] = defaultdict(list)
        for txn in transactions:
            amount = txn.get("amount", 0)
            currency = txn.get("currency", "NGN")
            threshold = REPORTING_THRESHOLDS.get(currency)
            if threshold is None or not (0.6 * threshold <= amount < threshold):
                continue
            is_cash = "cash" in (txn.get("transaction_type") or "").lower()
            party = "cash" if is_cash else (txn.get("counterparty_name") or txn.get("counterparty_id") or "unknown")
            groups[(txn.get("direction"), currency, party)].append(txn)

        for (direction, currency, party), group in groups.items():
            group.sort(key=lambda t: t.get("transaction_date", ""))
            for anchor in group:
                window = [t for t in group
                          if self._within_days(anchor.get("transaction_date", ""),
                                               t.get("transaction_date", ""), STRUCTURING_WINDOW_DAYS)]
                if len(window) >= STRUCTURING_MIN_COUNT:
                    evidence.append({
                        "pattern": "structuring",
                        "transaction_count": len(window),
                        "total_amount": sum(t.get("amount", 0) for t in window),
                        "threshold": REPORTING_THRESHOLDS[currency],
                        "currency": currency,
                        "direction": direction,
                        "party": party,
                        "window_days": STRUCTURING_WINDOW_DAYS,
                        "amounts": [t.get("amount", 0) for t in window],
                    })
                    break
            if evidence:
                break  # One finding is enough

        return {
            "typology": "structuring",
            "detected": len(evidence) > 0,
            "severity": "high",
            "description": "Multiple transactions structured just below reporting thresholds to avoid detection",
            "evidence": evidence,
            "regulatory_reference": "FATF Recommendation 20; CBN AML/CFT Reg Section 3.1.4; BSA 31 CFR 1010.311",
        }

    def _pass_through_pairs(self, transactions: list[dict], hours: int) -> list[dict]:
        """Inbound amounts sent on to a different counterparty, nearly whole, within
        ``hours``. Each outbound is used for at most one inbound."""
        ordered = sorted(transactions, key=lambda t: t.get("transaction_date", ""))
        used: set[int] = set()
        pairs = []
        for i, txn in enumerate(ordered):
            if txn.get("direction") != "inbound":
                continue
            amount_in = txn.get("amount", 0)
            if amount_in <= 0:
                continue
            for j in range(i + 1, len(ordered)):
                other = ordered[j]
                if j in used or other.get("direction") != "outbound":
                    continue
                if other.get("currency") != txn.get("currency"):
                    continue
                if (other.get("counterparty_name") or "") == (txn.get("counterparty_name") or ""):
                    continue  # back to the sender is round-tripping, not a hop
                if abs(amount_in - other.get("amount", 0)) / amount_in >= PASS_THROUGH_TOLERANCE:
                    continue
                if not self._within_hours(txn.get("transaction_date", ""), other.get("transaction_date", ""), hours):
                    continue
                used.add(j)
                pairs.append({
                    "inbound_amount": amount_in,
                    "outbound_amount": other.get("amount", 0),
                    "currency": txn.get("currency"),
                    "inbound_date": txn.get("transaction_date", ""),
                    "outbound_date": other.get("transaction_date", ""),
                    "counterparty_in": txn.get("counterparty_name", ""),
                    "counterparty_out": other.get("counterparty_name", ""),
                    "country_in": txn.get("counterparty_country", ""),
                    "country_out": other.get("counterparty_country", ""),
                })
                break
        return pairs

    @tool("typology.layering", args=lambda transactions, graph: {"transactions": len(transactions)}, result=_detector_view)
    def _detect_layering(self, transactions: list[dict], graph: dict) -> dict:
        """Layering: funds moved on through unrelated parties to hide their origin.

        Requires at least two matched hops (an inbound sent on, nearly whole, to a
        different counterparty within the layering window) that between them involve at
        least four distinct counterparties or three countries. Counting countries, or
        comparing a quarter's total inflow with its total outflow, is not enough: every
        importer and exporter would match.
        """
        evidence = []
        pairs = self._pass_through_pairs(transactions, LAYERING_HOP_HOURS)
        if len(pairs) >= LAYERING_MIN_HOPS:
            parties = {p["counterparty_in"] for p in pairs} | {p["counterparty_out"] for p in pairs}
            countries = {c for p in pairs for c in (p["country_in"], p["country_out"]) if c}
            if len(parties) >= 4 or len(countries) >= 3:
                evidence.append({
                    "pattern": "layering",
                    "hops": len(pairs),
                    "unique_counterparties": len(parties),
                    "countries_involved": sorted(countries),
                    "hop_window_hours": LAYERING_HOP_HOURS,
                    "pairs": pairs[:5],
                })

        return {
            "typology": "layering",
            "detected": len(evidence) > 0,
            "severity": "critical",
            "description": "Funds received and sent on through unrelated counterparties or jurisdictions to obscure their origin",
            "evidence": evidence,
            "regulatory_reference": "FATF Recommendation 1, 10; EU 6AMLD Article 3(1); CBN AML/CFT Reg Section 5.2",
        }

    @tool("typology.rapid_movement", args=lambda transactions: {"transactions": len(transactions)}, result=_detector_view)
    def _detect_rapid_movement(self, transactions: list[dict]) -> dict:
        """Rapid movement: an inbound amount sent on, nearly whole, within 48 hours."""
        evidence = [{"pattern": "rapid_movement", **p}
                    for p in self._pass_through_pairs(transactions, RAPID_MOVEMENT_HOURS)[:3]]
        return {
            "typology": "rapid_movement",
            "detected": len(evidence) > 0,
            "severity": "high",
            "description": "Funds received and quickly transferred out, suggesting pass-through activity",
            "evidence": evidence,
            "regulatory_reference": "FATF Recommendation 20; CBN AML/CFT Reg Section 3.1.5",
        }

    @tool("typology.round_tripping", args=lambda transactions: {"transactions": len(transactions)}, result=_detector_view)
    def _detect_round_tripping(self, transactions: list[dict]) -> dict:
        """Round-tripping: an amount sent to a counterparty and received back from the
        same counterparty, nearly whole, inside the round-trip window.

        Each return is matched to one earlier payment of a similar amount. Comparing a
        counterparty's total inflow with its total outflow is not enough: on random
        ordinary activity that test fired on about one account in six.
        """
        evidence = []

        by_counterparty = defaultdict(list)
        for txn in transactions:
            cp = txn.get("counterparty_name") or txn.get("counterparty_id", "unknown")
            by_counterparty[cp].append(txn)

        for cp, cp_txns in by_counterparty.items():
            ordered = sorted(cp_txns, key=lambda t: t.get("transaction_date", ""))
            used: set[int] = set()
            pairs = []
            for i, sent in enumerate(ordered):
                if sent.get("direction") != "outbound" or sent.get("amount", 0) <= 0:
                    continue
                for j in range(i + 1, len(ordered)):
                    back = ordered[j]
                    if j in used or back.get("direction") != "inbound":
                        continue
                    if back.get("currency") != sent.get("currency"):
                        continue
                    if abs(sent["amount"] - back.get("amount", 0)) / sent["amount"] >= PASS_THROUGH_TOLERANCE:
                        continue
                    if not self._within_days(sent.get("transaction_date", ""), back.get("transaction_date", ""),
                                             ROUND_TRIP_WINDOW_DAYS):
                        continue
                    used.add(j)
                    pairs.append((sent, back))
                    break
            if pairs:
                total_out = sum(s.get("amount", 0) for s, _ in pairs)
                total_in = sum(b.get("amount", 0) for _, b in pairs)
                evidence.append({
                    "pattern": "round_tripping",
                    "counterparty": cp,
                    "round_trips": len(pairs),
                    "sent": total_out,
                    "received": total_in,
                    "ratio": round(total_in / total_out, 2),
                    "window_days": ROUND_TRIP_WINDOW_DAYS,
                })

        return {
            "typology": "round_tripping",
            "detected": len(evidence) > 0,
            "severity": "critical",
            "description": "Funds sent to and received back from the same counterparty, suggesting circular flows",
            "evidence": evidence,
            "regulatory_reference": "FATF Recommendation 20; FinCEN Advisory FIN-2014-A005",
        }

    @tool("typology.funnel_account", args=lambda transactions: {"transactions": len(transactions)}, result=_detector_view)
    def _detect_funnel_account(self, transactions: list[dict]) -> dict:
        """Funnel account: credits from many different senders in a few days, then one
        outbound transfer that removes most of the total to a different country.

        FinCEN's description of a funnel account has funds collected in one geographic
        area and withdrawn in another. Without that condition a market trader who takes
        twenty customer payments and then pays a local wholesaler looks the same. Where
        the currency has a reporting threshold, the sweep must also reach it.
        """
        evidence = []
        inbound = sorted((t for t in transactions if t.get("direction") == "inbound"),
                         key=lambda t: t.get("transaction_date", ""))
        outbound = [t for t in transactions if t.get("direction") == "outbound"]
        for anchor in inbound:
            window = [t for t in inbound
                      if t.get("transaction_date", "") >= anchor.get("transaction_date", "")
                      and self._within_days(anchor.get("transaction_date", ""), t.get("transaction_date", ""),
                                            FUNNEL_WINDOW_DAYS)]
            senders = {t.get("counterparty_name") for t in window if t.get("counterparty_name")}
            if len(senders) < FUNNEL_MIN_SENDERS:
                continue
            total_in = sum(t.get("amount", 0) for t in window)
            last_in = max(t.get("transaction_date", "") for t in window)
            for out in outbound:
                if out.get("transaction_date", "") < anchor.get("transaction_date", ""):
                    continue
                if not self._within_days(last_in, out.get("transaction_date", ""), FUNNEL_SWEEP_DAYS):
                    continue
                sender_countries = {(t.get("counterparty_country") or "").upper() for t in window}
                out_country = (out.get("counterparty_country") or "").upper()
                if not out_country or out_country in sender_countries:
                    continue
                threshold = REPORTING_THRESHOLDS.get(out.get("currency"))
                if threshold is not None and out.get("amount", 0) < threshold:
                    continue
                if total_in > 0 and out.get("amount", 0) >= FUNNEL_SWEEP_SHARE * total_in:
                    evidence.append({
                        "pattern": "funnel_account",
                        "senders": len(senders),
                        "inbound_count": len(window),
                        "total_inbound": total_in,
                        "window_days": FUNNEL_WINDOW_DAYS,
                        "outbound_amount": out.get("amount", 0),
                        "outbound_counterparty": out.get("counterparty_name", ""),
                        "outbound_country": out.get("counterparty_country", ""),
                        "outbound_date": out.get("transaction_date", ""),
                    })
                    break
            if evidence:
                break

        return {
            "typology": "funnel_account",
            "detected": len(evidence) > 0,
            "severity": "high",
            "description": "Credits from many unrelated senders consolidated into one outbound transfer",
            "evidence": evidence,
            "regulatory_reference": "FATF Recommendation 20; FinCEN Advisory FIN-2014-A005",
        }
    @tool("typology.velocity_anomaly", args=lambda transactions: {"transactions": len(transactions)}, result=_detector_view)
    def _detect_velocity_anomaly(self, transactions: list[dict]) -> dict:
        """Detect unusual transaction velocity."""
        evidence = []

        sorted_txns = sorted(transactions, key=lambda t: t.get("transaction_date", ""))
        if len(sorted_txns) < 2:
            return {"typology": "velocity_anomaly", "detected": False, "severity": "medium",
                    "description": "", "evidence": [], "regulatory_reference": ""}

        # Count transactions in rolling windows
        for i, txn in enumerate(sorted_txns):
            date = txn.get("transaction_date", "")
            window_txns = [
                t for t in sorted_txns
                if self._within_days(date, t.get("transaction_date", ""), VELOCITY_WINDOW_DAYS)
            ]
            if len(window_txns) >= VELOCITY_THRESHOLD:
                total = sum(t.get("amount", 0) for t in window_txns)
                evidence.append({
                    "pattern": "velocity_anomaly",
                    "transaction_count": len(window_txns),
                    "window_days": VELOCITY_WINDOW_DAYS,
                    "total_amount": total,
                    "start_date": date,
                })
                break

        return {
            "typology": "velocity_anomaly",
            "detected": len(evidence) > 0,
            "severity": "medium",
            "description": f"Unusually high transaction frequency ({VELOCITY_THRESHOLD}+ in {VELOCITY_WINDOW_DAYS} days)",
            "evidence": evidence,
            "regulatory_reference": "FATF Recommendation 20; CBN AML/CFT Reg Section 3.1",
        }

    @tool("typology.high_risk_jurisdiction", args=lambda transactions: {"transactions": len(transactions)}, result=_detector_view)
    def _detect_high_risk_jurisdictions(self, transactions: list[dict]) -> dict:
        """Detect transactions involving high-risk jurisdictions."""
        HIGH_RISK = {
            "IR", "KP", "MM", "SY", "AF", "YE", "LY", "SO", "SD",  # FATF blacklist
            "PK", "NI", "HT", "BF", "CM", "CD", "MZ", "SS", "TZ",  # FATF greylist
        }
        evidence = []

        for txn in transactions:
            country = (txn.get("counterparty_country") or "").upper()
            if country in HIGH_RISK:
                evidence.append({
                    "pattern": "high_risk_jurisdiction",
                    "country": country,
                    "counterparty": txn.get("counterparty_name", ""),
                    "amount": txn.get("amount", 0),
                    "direction": txn.get("direction", ""),
                    "date": txn.get("transaction_date", ""),
                })

        return {
            "typology": "high_risk_jurisdiction",
            "detected": len(evidence) > 0,
            "severity": "high",
            "description": "Transactions involving FATF-listed high-risk/non-cooperative jurisdictions",
            "evidence": evidence,
            "regulatory_reference": "FATF High-Risk Jurisdictions; EU High-Risk Third Countries List; CBN Circular BSD/DIR/GEN/LAB/14/001",
        }

    def _compute_network_stats(self, transactions: list[dict], graph: dict) -> dict:
        """Compute network-level statistics."""
        if not transactions:
            return {}

        amounts = [t.get("amount", 0) for t in transactions]
        inbound = [t for t in transactions if t.get("direction") == "inbound"]
        outbound = [t for t in transactions if t.get("direction") == "outbound"]

        return {
            "total_transactions": len(transactions),
            "total_volume": sum(amounts),
            "avg_transaction": sum(amounts) / len(amounts) if amounts else 0,
            "max_transaction": max(amounts) if amounts else 0,
            "min_transaction": min(amounts) if amounts else 0,
            "inbound_count": len(inbound),
            "outbound_count": len(outbound),
            "inbound_volume": sum(t.get("amount", 0) for t in inbound),
            "outbound_volume": sum(t.get("amount", 0) for t in outbound),
            "unique_counterparties": len(graph.get("nodes", [])) - 1,
            "unique_countries": len(set(
                t.get("counterparty_country", "") for t in transactions if t.get("counterparty_country")
            )),
        }

    async def _llm_analyze(
        self, customer_data: dict, alert_data: dict,
        transactions: list[dict], typologies: list[dict]
    ) -> dict:
        """Use LLM for deeper narrative analysis of network patterns."""
        import json

        rows = [
            {"date": (x.get("transaction_date") or "")[:16], "direction": x.get("direction"),
             "amount": x.get("amount"), "currency": x.get("currency"), "type": x.get("transaction_type"),
             "counterparty": x.get("counterparty_name"), "country": x.get("counterparty_country")}
            for x in sorted(transactions, key=lambda x: x.get("transaction_date", ""))[:MAX_PROMPT_TRANSACTIONS]
        ]
        detected = [{"typology": t["typology"], "evidence": t.get("evidence", [])} for t in typologies]
        prompt = f"""Describe the fund flows on this account. Use only the transactions and detector results below.

CUSTOMER: {customer_data.get('name')} ({customer_data.get('customer_type')}), jurisdiction {customer_data.get('jurisdiction')}
ALERT: {json.dumps(alert_data.get('raw_data', {}), default=str)}

TRANSACTIONS ({len(transactions)} in total, oldest first{', first ' + str(MAX_PROMPT_TRANSACTIONS) + ' shown' if len(transactions) > MAX_PROMPT_TRANSACTIONS else ''}):
{json.dumps(rows, default=str)}

RULE DETECTOR RESULTS:
{json.dumps(detected, default=str)}

Say whether each detected typology is supported by the transactions, and whether an ordinary
business or personal explanation fits them. Do not state anything the data above does not show.
Respond as JSON with fields: narrative, key_findings (list), risk_indicators (list),
plausible_legitimate_explanation (string, empty if none)."""
        return await self.query_llm_json(prompt)

    def _within_days(self, date1: str, date2: str, days: int) -> bool:
        """Check if two date strings are within N days of each other."""
        try:
            d1 = datetime.fromisoformat(date1.replace("Z", "+00:00")) if date1 else None
            d2 = datetime.fromisoformat(date2.replace("Z", "+00:00")) if date2 else None
            if d1 and d2:
                return abs((d1 - d2).total_seconds()) <= days * 86400
        except (ValueError, TypeError):
            pass
        return False

    def _within_hours(self, date1: str, date2: str, hours: int) -> bool:
        """Check if two date strings are within N hours of each other."""
        try:
            d1 = datetime.fromisoformat(date1.replace("Z", "+00:00")) if date1 else None
            d2 = datetime.fromisoformat(date2.replace("Z", "+00:00")) if date2 else None
            if d1 and d2:
                return abs((d1 - d2).total_seconds()) <= hours * 3600
        except (ValueError, TypeError):
            pass
        return False
