import json
import os
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent / "data"


class KnowledgeBase:
    """Local regulatory knowledge base for compliance checks."""

    def __init__(self):
        self._sanctions = None
        self._pep = None
        self._regulations = {}

    @property
    def sanctions(self) -> list[dict]:
        if self._sanctions is None:
            self._sanctions = self._load_json("watchlists/sample_sanctions.json").get("entries", [])
        return self._sanctions

    @property
    def pep(self) -> list[dict]:
        if self._pep is None:
            self._pep = self._load_json("watchlists/sample_pep.json").get("entries", [])
        return self._pep

    def _load_json(self, relative_path: str) -> dict:
        """Load a JSON file from the data directory."""
        filepath = DATA_DIR / relative_path
        try:
            with open(filepath, "r") as f:
                return json.load(f)
        except FileNotFoundError:
            logger.warning(f"Data file not found: {filepath}")
            return {}
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON in: {filepath}")
            return {}

    def search_sanctions(self, name: str) -> list[dict]:
        """Search sanctions list for name matches."""
        if not name:
            return []

        name_lower = name.lower()
        matches = []

        for entry in self.sanctions:
            # Check primary name
            if self._fuzzy_match(name_lower, entry.get("name", "").lower()):
                matches.append({**entry, "match_type": "primary_name"})
                continue

            # Check aliases
            for alias in entry.get("aliases", []):
                if self._fuzzy_match(name_lower, alias.lower()):
                    matches.append({**entry, "match_type": "alias", "matched_alias": alias})
                    break

        return matches

    def search_pep(self, name: str, jurisdiction: str = "") -> list[dict]:
        """Search PEP database for matches."""
        if not name:
            return []

        name_lower = name.lower()
        matches = []

        for entry in self.pep:
            name_match = self._fuzzy_match(name_lower, entry.get("name", "").lower())
            jurisdiction_match = (
                not jurisdiction
                or entry.get("country", "").upper() == jurisdiction.upper()
            )

            if name_match:
                matches.append({
                    **entry,
                    "match_type": "name",
                    "jurisdiction_match": jurisdiction_match,
                })

            # Check associates
            for associate in entry.get("associates", []):
                if self._fuzzy_match(name_lower, associate.lower()):
                    matches.append({
                        **entry,
                        "match_type": "associate",
                        "matched_associate": associate,
                    })
                    break

        return matches

    def get_regulations(self, jurisdiction: str, alert_type: str) -> list[dict]:
        """Get applicable regulations for a jurisdiction and alert type."""
        regs = []

        # Always include FATF
        fatf = self._load_json("regulations/fatf_recommendations.json")
        regs.extend(fatf.get("key_recommendations", []))

        # Add jurisdiction-specific regulations
        if jurisdiction.upper() in ("NG", "NGA", "NIGERIA"):
            cbn = self._load_json("regulations/cbn_aml_cft.json")
            for reg in cbn.get("regulations", []):
                # Filter by relevance to alert type
                if alert_type == "transaction_monitoring" and reg.get("category") in (
                    "reporting", "due_diligence", "wire_transfer"
                ):
                    regs.append(reg)
                elif alert_type == "onboarding_screening" and reg.get("category") in (
                    "due_diligence", "record_keeping"
                ):
                    regs.append(reg)
                else:
                    regs.append(reg)

            ng_compliance = self._load_json("regulations/nigerian_compliance.json")
            regs.extend(ng_compliance.get("laws", []))

        return regs

    def get_reporting_thresholds(self, jurisdiction: str) -> dict:
        """Get reporting thresholds for a jurisdiction."""
        ng_compliance = self._load_json("regulations/nigerian_compliance.json")
        thresholds = ng_compliance.get("reporting_thresholds", {})
        return thresholds.get(jurisdiction.upper(), thresholds.get("NG", {}))

    def _fuzzy_match(self, query: str, target: str) -> bool:
        """Simple fuzzy matching - checks if query words appear in target."""
        if not query or not target:
            return False

        # Exact match
        if query == target:
            return True

        # Check if all query words appear in target
        query_words = query.split()
        target_words = target.split()

        if len(query_words) >= 2:
            matches = sum(1 for qw in query_words if any(qw in tw for tw in target_words))
            return matches >= len(query_words) * 0.6

        # Single word - check containment
        return query in target or target in query
