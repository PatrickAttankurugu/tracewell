"""Seed the database with demo data.

Delegates to backend.seed.seed_database (the rich 8-scenario seeder with
analysts, typology-bearing transactions, and a sample filed SAR) so that the
CLI (`python -m scripts.seed`) and the API/UI seed button produce identical data.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.seed import seed_database

if __name__ == "__main__":
    asyncio.run(seed_database())
