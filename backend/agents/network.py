import logging
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.prompts import NETWORK_ANALYSIS_PROMPT
from backend.services.tracing import tool

logger = logging.getLogger(__name__)

# Structuring threshold: transactions just under reporting limits
STRUCTURING_THRESHOLD_NGN = 5_000_000  # NGN 5M reporting threshold
STRUCTURING_THRESHOLD_USD = 10_000     # USD 10K BSA threshold
STRUCTURING_WINDOW_DAYS = 3
STRUCTURING_MIN_COUNT = 3

# Rapid movement: funds in and out within short period
RAPID_MOVEMENT_HOURS = 48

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

            # Detect typologies
            structuring = self._detect_structuring(transactions)
            if structuring["detected"]:
                typologies.append(structuring)
                risk_score_contribution += 25

            layering = self._detect_layering(transactions, graph_data)
            if layering["detected"]:
                typologies.append(layering)
                risk_score_contribution += 30

            rapid_movement = self._detect_rapid_movement(transactions)
            if rapid_movement["detected"]:
                typologies.append(rapid_movement)
                risk_score_contribution += 20

            round_tripping = self._detect_round_tripping(transactions)
            if round_tripping["detected"]:
                typologies.append(round_tripping)
                risk_score_contribution += 25

            velocity = self._detect_velocity_anomaly(transactions)
            if velocity["detected"]:
                typologies.append(velocity)
                risk_score_contribution += 15

            high_risk_jurisdictions = self._detect_high_risk_jurisdictions(transactions)
            if high_risk_jurisdictions["detected"]:
                typologies.append(high_risk_jurisdictions)
                risk_score_contribution += 20

        # Cap contribution
        risk_score_contribution = min(risk_score_contribution, 60)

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
            "llm_analysis": llm_analysis,
            "confidence_score": min(0.9, 0.5 + len(typologies) * 0.1),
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
        """Detect structuring: multiple transactions just below reporting threshold."""
        evidence = []

        # Group transactions by date windows
        sorted_txns = sorted(transactions, key=lambda t: t.get("transaction_date", ""))

        for i, txn in enumerate(sorted_txns):
            amount = txn.get("amount", 0)
            currency = txn.get("currency", "NGN")
            threshold = STRUCTURING_THRESHOLD_NGN if currency == "NGN" else STRUCTURING_THRESHOLD_USD

            # Check if amount is 60-99% of threshold (structuring pattern)
            if 0.6 * threshold <= amount < threshold:
                # Look for nearby transactions in window
                txn_date = txn.get("transaction_date", "")
                nearby = [
                    t for t in sorted_txns
                    if t != txn
                    and 0.6 * threshold <= t.get("amount", 0) < threshold
                    and self._within_days(txn_date, t.get("transaction_date", ""), STRUCTURING_WINDOW_DAYS)
                ]
                if len(nearby) >= STRUCTURING_MIN_COUNT - 1:
                    total = amount + sum(t.get("amount", 0) for t in nearby)
                    evidence.append({
                        "pattern": "structuring",
                        "transaction_count": len(nearby) + 1,
                        "total_amount": total,
                        "threshold": threshold,
                        "currency": currency,
                        "date_range": f"{txn_date} +{STRUCTURING_WINDOW_DAYS} days",
                        "amounts": [amount] + [t.get("amount", 0) for t in nearby],
                    })
                    break  # One finding is enough

        return {
            "typology": "structuring",
            "detected": len(evidence) > 0,
            "severity": "high",
            "description": "Multiple transactions structured just below reporting thresholds to avoid detection",
            "evidence": evidence,
            "regulatory_reference": "FATF Recommendation 20; CBN AML/CFT Reg Section 3.1.4; BSA 31 CFR 1010.311",
        }

    @tool("typology.layering", args=lambda transactions, graph: {"transactions": len(transactions)}, result=_detector_view)
    def _detect_layering(self, transactions: list[dict], graph: dict) -> dict:
        """Detect layering: complex chain of transactions to obscure fund origin."""
        evidence = []

        # Count unique counterparties
        unique_counterparties = set()
        for txn in transactions:
            cp = txn.get("counterparty_name") or txn.get("counterparty_id", "")
            if cp:
                unique_counterparties.add(cp)

        # High ratio of counterparties to transactions suggests layering
        txn_count = len(transactions)
        cp_count = len(unique_counterparties)

        # Check for multi-hop patterns: money in from A, out to B, in from C pattern
        inbound = [t for t in transactions if t.get("direction") == "inbound"]
        outbound = [t for t in transactions if t.get("direction") == "outbound"]

        if len(inbound) >= 2 and len(outbound) >= 2 and cp_count >= 4:
            # Check if inbound and outbound amounts are roughly matched
            total_in = sum(t.get("amount", 0) for t in inbound)
            total_out = sum(t.get("amount", 0) for t in outbound)

            if total_out > 0 and 0.7 <= total_in / total_out <= 1.3:
                evidence.append({
                    "pattern": "layering",
                    "unique_counterparties": cp_count,
                    "inbound_count": len(inbound),
                    "outbound_count": len(outbound),
                    "total_inbound": total_in,
                    "total_outbound": total_out,
                    "flow_ratio": round(total_in / total_out, 2),
                })

        # Check for international layering
        countries = set()
        for txn in transactions:
            country = txn.get("counterparty_country", "")
            if country:
                countries.add(country)
        if len(countries) >= 3:
            evidence.append({
                "pattern": "international_layering",
                "countries_involved": list(countries),
                "country_count": len(countries),
            })

        return {
            "typology": "layering",
            "detected": len(evidence) > 0,
            "severity": "critical",
            "description": "Complex transaction chains across multiple counterparties/jurisdictions to obscure fund origins",
            "evidence": evidence,
            "regulatory_reference": "FATF Recommendation 1, 10; EU 6AMLD Article 3(1); CBN AML/CFT Reg Section 5.2",
        }

    @tool("typology.rapid_movement", args=lambda transactions: {"transactions": len(transactions)}, result=_detector_view)
    def _detect_rapid_movement(self, transactions: list[dict]) -> dict:
        """Detect rapid movement: funds in and out within short period."""
        evidence = []
        sorted_txns = sorted(transactions, key=lambda t: t.get("transaction_date", ""))

        for i, txn in enumerate(sorted_txns):
            if txn.get("direction") != "inbound":
                continue
            inbound_date = txn.get("transaction_date", "")
            inbound_amount = txn.get("amount", 0)

            # Look for quick outbound
            for j in range(i + 1, len(sorted_txns)):
                other = sorted_txns[j]
                if other.get("direction") != "outbound":
                    continue
                outbound_amount = other.get("amount", 0)
                if abs(inbound_amount - outbound_amount) / max(inbound_amount, 1) < 0.15:
                    if self._within_hours(inbound_date, other.get("transaction_date", ""), RAPID_MOVEMENT_HOURS):
                        evidence.append({
                            "pattern": "rapid_movement",
                            "inbound_amount": inbound_amount,
                            "outbound_amount": outbound_amount,
                            "inbound_date": inbound_date,
                            "outbound_date": other.get("transaction_date", ""),
                            "counterparty_in": txn.get("counterparty_name", ""),
                            "counterparty_out": other.get("counterparty_name", ""),
                        })
                        break
            if len(evidence) >= 3:
                break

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
        """Detect round-tripping: funds returning to origin through intermediaries."""
        evidence = []

        # Group by counterparty
        by_counterparty = defaultdict(list)
        for txn in transactions:
            cp = txn.get("counterparty_name") or txn.get("counterparty_id", "unknown")
            by_counterparty[cp].append(txn)

        for cp, cp_txns in by_counterparty.items():
            inbound = [t for t in cp_txns if t.get("direction") == "inbound"]
            outbound = [t for t in cp_txns if t.get("direction") == "outbound"]

            if inbound and outbound:
                total_in = sum(t.get("amount", 0) for t in inbound)
                total_out = sum(t.get("amount", 0) for t in outbound)

                if total_out > 0 and 0.8 <= total_in / total_out <= 1.2:
                    evidence.append({
                        "pattern": "round_tripping",
                        "counterparty": cp,
                        "sent": total_out,
                        "received": total_in,
                        "ratio": round(total_in / total_out, 2),
                    })

        return {
            "typology": "round_tripping",
            "detected": len(evidence) > 0,
            "severity": "critical",
            "description": "Funds sent to and received back from the same counterparty, suggesting circular flows",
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
        prompt = f"""Analyze this transaction network for financial crime patterns:

CUSTOMER: {customer_data.get('name')} ({customer_data.get('customer_type')})
JURISDICTION: {customer_data.get('jurisdiction')}

TRANSACTION SUMMARY: {len(transactions)} transactions
DETECTED TYPOLOGIES: {json.dumps([t['typology'] for t in typologies])}

Provide a brief narrative analysis of the network patterns observed.
Focus on: fund flow patterns, counterparty relationships, and risk indicators.
Respond as JSON with fields: narrative, key_findings (list), risk_indicators (list)."""

        return await self.query_llm_json(prompt)

    def _within_days(self, date1: str, date2: str, days: int) -> bool:
        """Check if two date strings are within N days of each other."""
        try:
            d1 = datetime.fromisoformat(date1.replace("Z", "+00:00")) if date1 else None
            d2 = datetime.fromisoformat(date2.replace("Z", "+00:00")) if date2 else None
            if d1 and d2:
                return abs((d1 - d2).days) <= days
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
