import json
import logging
from pathlib import Path
from typing import Any

from backend.services.tracing import tool

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent / "data"


class KnowledgeBase:
    """Multi-jurisdiction regulatory knowledge base for compliance checks."""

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

    @tool(
        "watchlist.search_sanctions",
        args=lambda name: {"name": name},
        result=lambda r: {"hits": len(r), "matched": [m.get("name") for m in r]},
    )
    def search_sanctions(self, name: str) -> list[dict]:
        """Search sanctions list for name matches."""
        if not name:
            return []

        name_lower = name.lower()
        matches = []

        for entry in self.sanctions:
            if self._fuzzy_match(name_lower, entry.get("name", "").lower()):
                matches.append({**entry, "match_type": "primary_name"})
                continue

            for alias in entry.get("aliases", []):
                if self._fuzzy_match(name_lower, alias.lower()):
                    matches.append({**entry, "match_type": "alias", "matched_alias": alias})
                    break

        return matches

    @tool(
        "watchlist.search_pep",
        args=lambda name, jurisdiction="": {"name": name, "jurisdiction": jurisdiction},
        result=lambda r: {"hits": len(r), "matched": [m.get("name") for m in r]},
    )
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

            for associate in entry.get("associates", []):
                if self._fuzzy_match(name_lower, associate.lower()):
                    matches.append({
                        **entry,
                        "match_type": "associate",
                        "matched_associate": associate,
                    })
                    break

        return matches

    @tool(
        "regulations.lookup",
        args=lambda jurisdiction, alert_type: {"jurisdiction": jurisdiction, "alert_type": alert_type},
        result=lambda r: {"count": len(r), "ids": [x.get("id") or x.get("number") or x.get("title") for x in r]},
    )
    def get_regulations(self, jurisdiction: str, alert_type: str) -> list[dict]:
        """Get applicable regulations for a jurisdiction and alert type.

        Now supports multi-jurisdiction: NG (Nigeria), US, EU, GB, and FATF global baseline.
        """
        regs = []

        # Always include FATF (global baseline)
        fatf = self._load_json("regulations/fatf_recommendations.json")
        regs.extend(fatf.get("key_recommendations", []))

        jurisdiction_upper = jurisdiction.upper() if jurisdiction else ""

        # Nigerian regulations
        if jurisdiction_upper in ("NG", "NGA", "NIGERIA", ""):
            cbn = self._load_json("regulations/cbn_aml_cft.json")
            for reg in cbn.get("regulations", []):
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

        # EU regulations (6AMLD + AMLA)
        if jurisdiction_upper in ("EU", "DE", "FR", "IT", "ES", "NL", "BE", "AT", "IE", "PT", ""):
            eu = self._load_json("regulations/eu_amld.json")
            for reg in eu.get("regulations", []):
                if alert_type == "transaction_monitoring" and reg.get("category") in (
                    "reporting", "due_diligence", "criminal_liability"
                ):
                    regs.append(reg)
                else:
                    regs.append(reg)

        # US regulations (BSA/FinCEN)
        if jurisdiction_upper in ("US", "USA", ""):
            bsa = self._load_json("regulations/fincen_bsa.json")
            for reg in bsa.get("regulations", []):
                if alert_type == "transaction_monitoring" and reg.get("category") in (
                    "reporting", "due_diligence", "wire_transfer"
                ):
                    regs.append(reg)
                else:
                    regs.append(reg)

        return regs

    @tool(
        "regulations.reporting_thresholds",
        args=lambda jurisdiction: {"jurisdiction": jurisdiction},
        result=lambda r: {"keys": sorted(r.keys()) if isinstance(r, dict) else []},
    )
    def get_reporting_thresholds(self, jurisdiction: str) -> dict:
        """Get reporting thresholds for a jurisdiction (multi-jurisdiction)."""
        thresholds = {}

        jurisdiction_upper = jurisdiction.upper() if jurisdiction else "NG"

        # Nigerian thresholds
        ng_compliance = self._load_json("regulations/nigerian_compliance.json")
        ng_thresholds = ng_compliance.get("reporting_thresholds", {})
        thresholds["NG"] = ng_thresholds.get("NG", ng_thresholds)

        # EU thresholds
        eu = self._load_json("regulations/eu_amld.json")
        thresholds["EU"] = eu.get("reporting_thresholds", {})

        # US thresholds
        bsa = self._load_json("regulations/fincen_bsa.json")
        thresholds["US"] = bsa.get("reporting_thresholds", {})

        if jurisdiction_upper in thresholds:
            return thresholds[jurisdiction_upper]

        return thresholds

    def get_high_risk_countries(self) -> list[str]:
        """Get combined list of high-risk countries from all frameworks."""
        countries = set()

        # FATF
        fatf = self._load_json("regulations/fatf_recommendations.json")
        countries.update(fatf.get("high_risk_jurisdictions", []))

        # EU
        eu = self._load_json("regulations/eu_amld.json")
        countries.update(eu.get("high_risk_third_countries", []))

        return sorted(countries)

    def _fuzzy_match(self, query: str, target: str) -> bool:
        """Simple fuzzy matching - checks if query words appear in target."""
        if not query or not target:
            return False

        if query == target:
            return True

        query_words = query.split()
        target_words = target.split()

        if len(query_words) >= 2:
            matches = sum(1 for qw in query_words if any(qw in tw for tw in target_words))
            return matches >= len(query_words) * 0.6

        return query in target or target in query
