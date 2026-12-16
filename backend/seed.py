"""
Tracewell Seed Script - Generates SYNTHETIC financial crime investigation data.

Every person, company, bank and transaction here is invented for the demo. Any
resemblance to a real person or organisation is coincidental.

Creates customers, transactions with known typologies (structuring, layering,
round-tripping, rapid movement), alerts, and triggers investigations.

Usage: python -m backend.seed
"""
import asyncio
import random
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from backend.database import engine, Base, async_session
from backend.models.customer import Customer
from backend.models.transaction import Transaction
from backend.models.alert import Alert
from backend.models.investigation import Investigation
from backend.models.audit_log import AuditLog
from backend.models.analyst import Analyst, AnalystRole
from backend.models.sar_report import SARReport, SARStatus


# --- Realistic seed data ---

NIGERIAN_NAMES = [
    "Adebayo Okonkwo", "Chidinma Nwosu", "Emeka Adeyemi", "Fatima Bello",
    "Ibrahim Musa", "Ngozi Eze", "Olumide Afolabi", "Aisha Abdullahi",
    "Chukwuemeka Igwe", "Yetunde Bakare",
]

CORPORATE_NAMES = [
    "Sahara Energy Holdings Ltd", "West African Commodities Plc",
    "Crystal Petroleum Services", "Greenfield Agro-Allied Corp",
    "Golden Gate Import-Export Ltd", "Neptune Maritime Solutions",
]

# All institutions below are invented. No real bank, company or client appears in the
# seed data. See docs/DATA.md for provenance.
BANKS = [
    "Lagoon Commercial Bank", "Harmattan Trust Bank", "Niger Delta Savings Bank",
    "Savanna Merchant Bank", "Kola Nut Microfinance", "Atlantic Coast Bank",
    "Plateau Cooperative Bank", "Sahel Union Bank", "Baobab Capital Bank", "Okra Street Bank",
]

INTERNATIONAL_BANKS = [
    ("Northbridge Bank", "GB"), ("Rhinegate Bank", "DE"), ("Hudson Pier Bank", "US"),
    ("Thamesway Bank", "GB"), ("Seine Credit", "FR"), ("Alpine Ledger Bank", "CH"),
    ("Pearl River Trade Bank", "CN"), ("Gulf Crescent Bank", "AE"),
    ("Falcon Harbour Bank", "AE"), ("Iberia Coast Bank", "ES"),
]

HIGH_RISK_COUNTERPARTIES = [
    ("Desert Lantern Trading", "SY", "Synthetic Bank SY"),
    ("Northern Star Commerce", "KP", "Synthetic Bank KP"),
    ("Hindu Kush Minerals", "AF", "Synthetic Bank AF"),
]

LEGITIMATE_COUNTERPARTIES = [
    ("Savanna Cement Industries", "NG"), ("Bright Signal Telecom", "NG"), ("Delta Basin Energy", "NG"),
    ("Coastline Consumer Goods", "GB"), ("Alpine Foods West Africa", "CH"),
    ("Cloudpeak Software", "US"), ("Nimbus Hosting Services", "US"),
    ("Sunrise Motors", "JP"), ("Hanbit Electronics", "KR"),
    ("Jade Network Equipment", "CN"),
]

CHANNELS = ["online", "branch", "mobile", "atm", "swift"]

ALERT_DESCRIPTIONS = {
    "structuring": "Multiple cash deposits detected just below NGN 5,000,000 threshold within 72-hour window. Pattern consistent with deliberate structuring to avoid CTR filing.",
    "layering": "Complex web of transfers across multiple jurisdictions (NG->AE->CH->NG) with no clear business purpose. Amounts fragmented and reconverging.",
    "round_tripping": "Funds sent to counterparty and received back within 30 days with minimal difference. Pattern repeated 3 times in 6 months.",
    "rapid_movement": "Large inbound wire immediately followed by outbound transfer within 24 hours. Account used as pass-through.",
    "pep_screening": "Customer identified as associate of Politically Exposed Person. Enhanced due diligence required per CBN regulations.",
    "high_risk_jurisdiction": "Transaction involving FATF-listed high-risk jurisdiction detected. Customer has multiple connections to sanctioned countries.",
    "sanctions_match": "Potential sanctions list match detected during periodic screening. Customer name closely matches an entry on the (synthetic) sanctions list.",
    "unusual_volume": "Transaction volume increased 400% compared to 6-month average. No corresponding change in business profile.",
}


def _rand_date(days_back: int = 90) -> datetime:
    """Random datetime within last N days."""
    return datetime.now(timezone.utc) - timedelta(
        days=random.randint(0, days_back),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
    )


def _generate_structuring_transactions(customer_id: uuid.UUID, count: int = 8) -> list[Transaction]:
    """Generate structuring pattern: amounts just below NGN 5M threshold."""
    txns = []
    base_date = _rand_date(30)

    for i in range(count):
        amount = random.uniform(3_500_000, 4_900_000)  # Just below 5M
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type="cash_deposit",
            amount=round(amount, 2),
            currency="NGN",
            direction="inbound",
            counterparty_name="Cash Deposit",
            channel=random.choice(["branch", "atm"]),
            status="completed",
            reference=f"DEP-{random.randint(100000, 999999)}",
            risk_flags={"near_threshold": True, "pattern": "structuring"},
            transaction_date=base_date + timedelta(hours=random.randint(1, 72)),
        ))

    # Add some normal transactions to mix
    for _ in range(3):
        cp = random.choice(LEGITIMATE_COUNTERPARTIES)
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type="wire_transfer",
            amount=round(random.uniform(100_000, 2_000_000), 2),
            currency="NGN",
            direction=random.choice(["inbound", "outbound"]),
            counterparty_name=cp[0],
            counterparty_country=cp[1],
            counterparty_bank=random.choice(BANKS),
            channel="online",
            status="completed",
            reference=f"TRF-{random.randint(100000, 999999)}",
            transaction_date=_rand_date(60),
        ))

    return txns


def _generate_layering_transactions(customer_id: uuid.UUID) -> list[Transaction]:
    """Generate layering pattern: complex chain across jurisdictions."""
    txns = []
    base_date = _rand_date(45)
    base_amount = random.uniform(10_000_000, 50_000_000)

    # Money comes in from multiple sources
    sources = random.sample(INTERNATIONAL_BANKS, 4)
    for i, (bank, country) in enumerate(sources):
        amount = base_amount / len(sources) * random.uniform(0.9, 1.1)
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type="international_wire",
            amount=round(amount, 2),
            currency="NGN",
            direction="inbound",
            counterparty_name=f"Entity-{chr(65+i)} Holdings",
            counterparty_bank=bank,
            counterparty_country=country,
            channel="swift",
            status="completed",
            reference=f"SWIFT-IN-{random.randint(100000, 999999)}",
            transaction_date=base_date + timedelta(days=i, hours=random.randint(1, 12)),
        ))

    # Money goes out to different entities
    destinations = random.sample(INTERNATIONAL_BANKS, 4)
    for i, (bank, country) in enumerate(destinations):
        amount = base_amount / len(destinations) * random.uniform(0.85, 1.05)
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type="international_wire",
            amount=round(amount, 2),
            currency="NGN",
            direction="outbound",
            counterparty_name=f"Subsidiary-{chr(75+i)} Corp",
            counterparty_bank=bank,
            counterparty_country=country,
            channel="swift",
            status="completed",
            reference=f"SWIFT-OUT-{random.randint(100000, 999999)}",
            transaction_date=base_date + timedelta(days=len(sources) + i, hours=random.randint(1, 12)),
        ))

    return txns


def _generate_round_tripping_transactions(customer_id: uuid.UUID) -> list[Transaction]:
    """Generate round-tripping: funds going out and coming back."""
    txns = []
    counterparty = random.choice(LEGITIMATE_COUNTERPARTIES)

    for cycle in range(3):
        amount = random.uniform(5_000_000, 20_000_000)
        base_date = _rand_date(60) + timedelta(days=cycle * 20)

        # Send out
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type="wire_transfer",
            amount=round(amount, 2),
            currency="NGN",
            direction="outbound",
            counterparty_name=counterparty[0],
            counterparty_country=counterparty[1],
            counterparty_bank=random.choice(BANKS),
            channel="online",
            status="completed",
            reference=f"OUT-{random.randint(100000, 999999)}",
            transaction_date=base_date,
        ))

        # Receive back (similar amount)
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type="wire_transfer",
            amount=round(amount * random.uniform(0.95, 1.05), 2),
            currency="NGN",
            direction="inbound",
            counterparty_name=counterparty[0],
            counterparty_country=counterparty[1],
            counterparty_bank=random.choice(BANKS),
            channel="online",
            status="completed",
            reference=f"IN-{random.randint(100000, 999999)}",
            transaction_date=base_date + timedelta(days=random.randint(5, 15)),
        ))

    return txns


def _generate_rapid_movement_transactions(customer_id: uuid.UUID) -> list[Transaction]:
    """Generate rapid movement: funds in and out within hours."""
    txns = []

    for _ in range(4):
        amount = random.uniform(8_000_000, 30_000_000)
        base_date = _rand_date(30)
        src = random.choice(INTERNATIONAL_BANKS)
        dst = random.choice(INTERNATIONAL_BANKS)

        # Inbound
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type="international_wire",
            amount=round(amount, 2),
            currency="NGN",
            direction="inbound",
            counterparty_name=f"Global Trade {src[1]}",
            counterparty_bank=src[0],
            counterparty_country=src[1],
            channel="swift",
            status="completed",
            reference=f"RAPID-IN-{random.randint(100000, 999999)}",
            transaction_date=base_date,
        ))

        # Outbound within hours
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type="international_wire",
            amount=round(amount * random.uniform(0.92, 0.98), 2),
            currency="NGN",
            direction="outbound",
            counterparty_name=f"Pacific Holdings {dst[1]}",
            counterparty_bank=dst[0],
            counterparty_country=dst[1],
            channel="swift",
            status="completed",
            reference=f"RAPID-OUT-{random.randint(100000, 999999)}",
            transaction_date=base_date + timedelta(hours=random.randint(2, 18)),
        ))

    return txns


def _generate_normal_transactions(customer_id: uuid.UUID, count: int = 12) -> list[Transaction]:
    """Generate legitimate-looking normal transactions."""
    txns = []
    for _ in range(count):
        cp = random.choice(LEGITIMATE_COUNTERPARTIES)
        txn_type = random.choice(["wire_transfer", "pos_payment", "internal_transfer"])
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type=txn_type,
            amount=round(random.uniform(50_000, 3_000_000), 2),
            currency="NGN",
            direction=random.choice(["inbound", "outbound"]),
            counterparty_name=cp[0],
            counterparty_country=cp[1],
            counterparty_bank=random.choice(BANKS),
            channel=random.choice(CHANNELS),
            status="completed",
            reference=f"NRM-{random.randint(100000, 999999)}",
            transaction_date=_rand_date(90),
        ))
    return txns


def _generate_high_risk_transactions(customer_id: uuid.UUID) -> list[Transaction]:
    """Generate transactions involving high-risk jurisdictions."""
    txns = []
    for cp_name, cp_country, cp_bank in HIGH_RISK_COUNTERPARTIES:
        amount = random.uniform(5_000_000, 25_000_000)
        txns.append(Transaction(
            customer_id=customer_id,
            transaction_type="international_wire",
            amount=round(amount, 2),
            currency="NGN",
            direction=random.choice(["inbound", "outbound"]),
            counterparty_name=cp_name,
            counterparty_country=cp_country,
            counterparty_bank=cp_bank,
            channel="swift",
            status="completed",
            reference=f"HRJ-{random.randint(100000, 999999)}",
            risk_flags={"high_risk_jurisdiction": True},
            transaction_date=_rand_date(45),
        ))

    # Add some normal ones too
    txns.extend(_generate_normal_transactions(customer_id, 5))
    return txns


async def seed_database():
    """Seed the database with realistic demo data."""
    print("Tracewell Database Seeder")
    print("=" * 50)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as db:
        # Check if already seeded
        from sqlalchemy import select, func
        count = (await db.execute(select(func.count(Customer.id)))).scalar()
        if count and count > 0:
            print(f"Database already has {count} customers. Clearing and re-seeding...")
            await db.execute(text("DELETE FROM case_notes"))
            await db.execute(text("DELETE FROM audit_logs"))
            await db.execute(text("DELETE FROM sar_reports"))
            await db.execute(text("DELETE FROM findings"))
            await db.execute(text("DELETE FROM investigations"))
            await db.execute(text("DELETE FROM alerts"))
            await db.execute(text("DELETE FROM transactions"))
            await db.execute(text("DELETE FROM customers"))
            await db.execute(text("DELETE FROM analysts"))
            await db.commit()

        customers = []
        all_transactions = []
        alerts_to_create = []

        # --- Scenario 1: Structuring suspect ---
        print("\n[1/8] Creating structuring suspect...")
        c1 = Customer(
            name="Ibrahim Musa",
            customer_type="individual",
            jurisdiction="NG",
            risk_rating="medium",
            kyc_data={
                "id_document": "NIN-12345678",
                "id_expiry": "2027-06-15",
                "proof_of_address": "utility_bill",
                "occupation": "Trader",
                "source_of_funds": "Business income",
                "phone": "+234-803-555-1234",
                "date_of_birth": "1985-03-12",
            },
        )
        db.add(c1)
        await db.flush()
        customers.append(c1)
        txns = _generate_structuring_transactions(c1.id)
        all_transactions.extend(txns)
        alerts_to_create.append(("transaction_monitoring", c1.id, "high", "structuring"))

        # --- Scenario 2: International layering network ---
        print("[2/8] Creating layering network suspect...")
        c2 = Customer(
            name="Crystal Petroleum Services",
            customer_type="corporate",
            jurisdiction="NG",
            risk_rating="high",
            kyc_data={
                "registration_number": "RC-987654",
                "incorporation_date": "2019-01-15",
                "directors": ["Emeka Adeyemi", "Chen Wei", "Tomas Reyvald"],
                "beneficial_owner": "Emeka Adeyemi",
                "business_type": "Oil & Gas Services",
                "annual_turnover": "NGN 500,000,000",
            },
        )
        db.add(c2)
        await db.flush()
        customers.append(c2)
        txns = _generate_layering_transactions(c2.id)
        all_transactions.extend(txns)
        alerts_to_create.append(("transaction_monitoring", c2.id, "critical", "layering"))

        # --- Scenario 3: Round-tripping suspect ---
        print("[3/8] Creating round-tripping suspect...")
        c3 = Customer(
            name="Adebayo Okonkwo",
            customer_type="individual",
            jurisdiction="NG",
            risk_rating="medium",
            kyc_data={
                "id_document": "PASSPORT-A12345678",
                "id_expiry": "2025-01-10",  # Expired!
                "proof_of_address": "bank_statement",
                "occupation": "Consultant",
                "source_of_funds": "Consulting fees",
                "phone": "+234-701-555-9876",
            },
        )
        db.add(c3)
        await db.flush()
        customers.append(c3)
        txns = _generate_round_tripping_transactions(c3.id)
        all_transactions.extend(txns)
        alerts_to_create.append(("transaction_monitoring", c3.id, "high", "round_tripping"))

        # --- Scenario 4: Rapid movement / pass-through ---
        print("[4/8] Creating rapid movement suspect...")
        c4 = Customer(
            name="Golden Gate Import-Export Ltd",
            customer_type="corporate",
            jurisdiction="NG",
            risk_rating="high",
            kyc_data={
                "registration_number": "RC-456789",
                "incorporation_date": "2023-06-01",
                "directors": ["Fatima Bello"],
                "beneficial_owner": "Fatima Bello",
                "business_type": "Import/Export",
                "annual_turnover": "NGN 200,000,000",
                "document_name": "golden gate import ltd",  # Name mismatch!
            },
        )
        db.add(c4)
        await db.flush()
        customers.append(c4)
        txns = _generate_rapid_movement_transactions(c4.id)
        all_transactions.extend(txns)
        alerts_to_create.append(("transaction_monitoring", c4.id, "critical", "rapid_movement"))

        # --- Scenario 5: PEP associate ---
        print("[5/8] Creating PEP associate...")
        c5 = Customer(
            name="Chidera Lanwick",
            customer_type="individual",
            jurisdiction="NG",
            risk_rating="unrated",
            kyc_data={
                "id_document": "NIN-87654321",
                "id_expiry": "2028-09-30",
                "proof_of_address": "utility_bill",
                "occupation": "Businesswoman",
                "source_of_funds": "Real estate investments",
                "phone": "+234-802-555-4567",
            },
        )
        db.add(c5)
        await db.flush()
        customers.append(c5)
        txns = _generate_normal_transactions(c5.id, 15)
        all_transactions.extend(txns)
        alerts_to_create.append(("onboarding_screening", c5.id, "medium", "pep_screening"))

        # --- Scenario 6: High-risk jurisdiction exposure ---
        print("[6/8] Creating high-risk jurisdiction case...")
        c6 = Customer(
            name="Sahara Energy Holdings Ltd",
            customer_type="corporate",
            jurisdiction="NG",
            risk_rating="medium",
            kyc_data={
                "registration_number": "RC-111222",
                "incorporation_date": "2015-03-20",
                "directors": ["Olumide Afolabi", "Ali Hassan"],
                "beneficial_owner": "Olumide Afolabi",
                "business_type": "Energy Trading",
                "annual_turnover": "NGN 2,000,000,000",
            },
        )
        db.add(c6)
        await db.flush()
        customers.append(c6)
        txns = _generate_high_risk_transactions(c6.id)
        all_transactions.extend(txns)
        alerts_to_create.append(("transaction_monitoring", c6.id, "high", "high_risk_jurisdiction"))

        # --- Scenario 7: Clean customer (for contrast) ---
        print("[7/8] Creating clean customer...")
        c7 = Customer(
            name="Yetunde Bakare",
            customer_type="individual",
            jurisdiction="NG",
            risk_rating="low",
            kyc_data={
                "id_document": "NIN-55667788",
                "id_expiry": "2029-12-31",
                "proof_of_address": "utility_bill",
                "occupation": "Teacher",
                "source_of_funds": "Salary",
                "phone": "+234-809-555-1111",
            },
        )
        db.add(c7)
        await db.flush()
        customers.append(c7)
        txns = _generate_normal_transactions(c7.id, 8)
        all_transactions.extend(txns)
        alerts_to_create.append(("periodic_review", c7.id, "low", "unusual_volume"))

        # --- Scenario 8: Sanctions near-match ---
        print("[8/8] Creating sanctions screening case...")
        c8 = Customer(
            name="Idris Valcourt Amani",
            customer_type="individual",
            jurisdiction="AE",
            risk_rating="unrated",
            kyc_data={
                "id_document": "PASSPORT-AE789456",
                "id_expiry": "2027-03-15",
                "proof_of_address": "bank_statement",
                "occupation": "Import/Export",
                "source_of_funds": "Business",
                "phone": "+971-50-555-7890",
            },
        )
        db.add(c8)
        await db.flush()
        customers.append(c8)
        txns = _generate_normal_transactions(c8.id, 10)
        # Add some international transactions
        for bank, country in random.sample(INTERNATIONAL_BANKS, 3):
            txns.append(Transaction(
                customer_id=c8.id,
                transaction_type="international_wire",
                amount=round(random.uniform(3_000_000, 15_000_000), 2),
                currency="NGN",
                direction=random.choice(["inbound", "outbound"]),
                counterparty_name=f"Trade Corp {country}",
                counterparty_bank=bank,
                counterparty_country=country,
                channel="swift",
                status="completed",
                reference=f"INT-{random.randint(100000, 999999)}",
                transaction_date=_rand_date(45),
            ))
        all_transactions.extend(txns)
        alerts_to_create.append(("onboarding_screening", c8.id, "high", "sanctions_match"))

        # --- Save all transactions ---
        print(f"\nSaving {len(all_transactions)} transactions...")
        for txn in all_transactions:
            db.add(txn)
        await db.commit()

        # --- Create alerts (without auto-triggering investigations) ---
        print(f"Creating {len(alerts_to_create)} alerts...")
        for alert_type, customer_id, priority, scenario in alerts_to_create:
            alert = Alert(
                type=alert_type,
                source="system" if alert_type == "transaction_monitoring" else "screening",
                customer_id=customer_id,
                priority=priority,
                raw_data={
                    "description": ALERT_DESCRIPTIONS.get(scenario, "Suspicious activity detected"),
                    "scenario": scenario,
                },
                processed=False,
            )
            db.add(alert)
            await db.flush()

            # Create investigation
            investigation = Investigation(
                alert_id=alert.id,
                customer_id=customer_id,
                status="pending",
            )
            db.add(investigation)

        await db.commit()

        # --- Seed analysts (case ownership / maker-checker) ---
        from sqlalchemy import select, func
        analysts = [
            Analyst(name="Amara Okafor", email="amara.okafor@tracewell.demo", role=AnalystRole.analyst.value),
            Analyst(name="Tunde Bakare", email="tunde.bakare@tracewell.demo", role=AnalystRole.senior_analyst.value),
            Analyst(name="Zainab Mohammed", email="zainab.mohammed@tracewell.demo", role=AnalystRole.compliance_officer.value),
        ]
        for a in analysts:
            db.add(a)
        await db.flush()

        # Assign the first few investigations to analysts (round-robin).
        invs = (await db.execute(select(Investigation).limit(6))).scalars().all()
        for i, inv in enumerate(invs):
            a = analysts[i % len(analysts)]
            inv.assigned_analyst_id = a.id
            inv.assigned_analyst_name = a.name

        # --- Seed one illustrative filed SAR so the pipeline view has content ---
        if invs:
            target = invs[0]
            target.risk_score = 88.0
            target.risk_level = "critical"
            target.status = "completed"
            sar = SARReport(
                investigation_id=target.id,
                reference_number=f"SAR-{datetime.now(timezone.utc).year}-000001",
                narrative=(
                    "This Suspicious Activity Report concerns a corporate customer exhibiting a "
                    "structuring pattern: multiple cash deposits placed just below the NGN 5,000,000 "
                    "reporting threshold within a 72-hour window, aggregating to NGN 31,400,000. The "
                    "pattern is consistent with deliberate evasion of currency transaction reporting "
                    "obligations under the CBN AML/CFT Regulations and FATF Recommendation 20. "
                    "Enhanced due diligence and filing with the NFIU are recommended."
                ),
                risk_indicators=[
                    "Structuring below NGN 5M threshold",
                    "8 deposits within 72 hours",
                    "No legitimate business rationale on file",
                ],
                status=SARStatus.filed.value,
                filing_priority="urgent",
                reviewed_by="Zainab Mohammed",
                regulatory_deadline=datetime.now(timezone.utc) + timedelta(hours=72),
                submitted_at=datetime.now(timezone.utc),
                filed_at=datetime.now(timezone.utc),
            )
            db.add(sar)
        await db.commit()

        # Print summary
        customer_count = (await db.execute(select(func.count(Customer.id)))).scalar()
        txn_count = (await db.execute(select(func.count(Transaction.id)))).scalar()
        alert_count = (await db.execute(select(func.count(Alert.id)))).scalar()
        inv_count = (await db.execute(select(func.count(Investigation.id)))).scalar()

        print(f"\n{'=' * 50}")
        print(f"Seeding complete!")
        print(f"  Customers:      {customer_count}")
        print(f"  Transactions:   {txn_count}")
        print(f"  Alerts:         {alert_count}")
        print(f"  Investigations: {inv_count}")
        print(f"{'=' * 50}")
        print(f"\nScenarios seeded:")
        print(f"  1. Ibrahim Musa         - Structuring (cash deposits below threshold)")
        print(f"  2. Crystal Petroleum    - International layering network")
        print(f"  3. Adebayo Okonkwo      - Round-tripping + expired ID")
        print(f"  4. Golden Gate I/E      - Rapid movement / pass-through")
        print(f"  5. Chidera Lanwick      - PEP associate screening")
        print(f"  6. Sahara Energy        - High-risk jurisdiction exposure")
        print(f"  7. Yetunde Bakare       - Clean customer (low risk)")
        print(f"  8. Idris Valcourt Amani - Sanctions near-match")
        print(f"\nRun investigations via API: POST /api/v1/alerts/ or use the dashboard")


if __name__ == "__main__":
    asyncio.run(seed_database())
