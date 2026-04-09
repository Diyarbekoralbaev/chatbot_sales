"""Anamarket public API wrapper.

We need to enrich LLM prompt with the product that created the lead.
Lead name format example:
  "Batirniyaz Muratbaev - Buyurtma raqami: rzUKWYcYjV"

We extract flow code (rzUKWYcYjV) and call:
  GET https://www.anamarket.uz/api/products/flow?flow=<code>

Response is a JSON with product details (shape may change).
We keep a compact markdown summary for prompting.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import httpx

logger = logging.getLogger(__name__)


ANAMARKET_BASE_URL = "https://www.anamarket.uz"


async def fetch_product_by_flow(*, flow: str, timeout: float = 15.0) -> Dict[str, Any]:
    url = f"{ANAMARKET_BASE_URL}/api/products/flow"
    params = {"flow": flow}

    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.get(url, params=params)

    r.raise_for_status()
    return r.json() if r.content else {}


def _pick(d: Dict[str, Any], *keys: str) -> Optional[Any]:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def product_json_to_markdown(data: Dict[str, Any], *, max_chars: int = 3000) -> str:
    """Convert Anamarket product JSON (unknown shape) into compact markdown."""

    # Sometimes data may be nested: {"data": {...}} or {"product": {...}}
    product = data
    if isinstance(data.get("data"), dict):
        product = data["data"]
    elif isinstance(data.get("product"), dict):
        product = data["product"]

    name = _pick(product, "name", "title")
    price = _pick(product, "price", "sale_price", "current_price")
    currency = _pick(product, "currency")
    sku = _pick(product, "sku", "article", "code")
    brand = _pick(product, "brand")
    url = _pick(product, "url", "link", "permalink")

    description = _pick(product, "description", "desc")
    if isinstance(description, str):
        description = " ".join(description.split())

    # Common attribute containers
    attrs = _pick(product, "attributes", "params", "characteristics")

    lines = ["### PRODUCT INFO"]
    if name:
        lines.append(f"- **Name:** {name}")
    if price is not None:
        lines.append(f"- **Price:** {price}{(' ' + str(currency)) if currency else ''}")
    if brand:
        lines.append(f"- **Brand:** {brand}")
    if sku:
        lines.append(f"- **SKU:** {sku}")
    if url:
        lines.append(f"- **Link:** {url}")

    if description:
        # keep short
        descr = str(description)
        if len(descr) > 600:
            descr = descr[:600].rstrip() + "…"
        lines.append(f"- **Description:** {descr}")

    # Attributes: try best-effort flatten key/value
    if isinstance(attrs, dict) and attrs:
        items = list(attrs.items())[:20]
        lines.append("- **Attributes:**")
        for k, v in items:
            if v in (None, ""):
                continue
            val = v
            if isinstance(v, (list, tuple)):
                val = ", ".join(str(x) for x in v[:5])
            lines.append(f"  - {k}: {val}")

    md = "\n".join(lines)
    if len(md) > max_chars:
        md = md[:max_chars].rstrip() + "…"
    return md

