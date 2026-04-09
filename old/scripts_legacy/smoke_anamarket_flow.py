"""Smoke test: parse Anamarket flow code from lead name and fetch product info.

Usage:
  python scripts/smoke_anamarket_flow.py "Batirniyaz Muratbaev - Buyurtma raqami: rzUKWYcYjV"

Prints a compact markdown summary of product data.
"""

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import re

from app.services.anamarket_api import fetch_product_by_flow, product_json_to_markdown


async def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2

    lead_name = sys.argv[1]
    m = re.search(r"Buyurtma\s+raqami\s*:\s*([A-Za-z0-9_-]+)", lead_name, re.IGNORECASE)
    if not m:
        print("Couldn't find flow code in lead_name")
        return 1

    flow = m.group(1)
    data = await fetch_product_by_flow(flow=flow)
    print(product_json_to_markdown(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

