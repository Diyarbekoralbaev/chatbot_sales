"""Anamarket public API wrapper.

Used exclusively by the Anamarket pipeline's prompt_builder. Extracts
a `flow` code from the lead name and fetches product details to inject
into the LLM system prompt via `{product_info_from_api}`.

Lead-name format we match:
    "Batirniyaz Muratbaev - Buyurtma raqami: rzUKWYcYjV"

Endpoint:
    GET https://www.anamarket.uz/api/products/flow?flow=<code>
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

ANAMARKET_BASE_URL = "https://www.anamarket.uz"


async def fetch_product_by_flow(*, flow: str, timeout: float = 15.0) -> dict[str, Any]:
    url = f"{ANAMARKET_BASE_URL}/api/products/flow"
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.get(url, params={"flow": flow})
    r.raise_for_status()
    return r.json() if r.content else {}


def _pick(d: dict[str, Any], *keys: str) -> Any | None:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def product_json_to_markdown(data: dict[str, Any], *, max_chars: int = 3000) -> str:
    """Convert Anamarket product JSON (variable shape) into compact markdown."""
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
    attrs = _pick(product, "attributes", "params", "characteristics")

    lines = ["### PRODUCT INFO"]
    if name:
        lines.append(f"- **Name:** {name}")
    if price is not None:
        suffix = f" {currency}" if currency else ""
        lines.append(f"- **Price:** {price}{suffix}")
    if brand:
        lines.append(f"- **Brand:** {brand}")
    if sku:
        lines.append(f"- **SKU:** {sku}")
    if url:
        lines.append(f"- **Link:** {url}")
    if description:
        desc = str(description)
        if len(desc) > 600:
            desc = desc[:600].rstrip() + "…"
        lines.append(f"- **Description:** {desc}")

    if isinstance(attrs, dict) and attrs:
        lines.append("- **Attributes:**")
        for k, v in list(attrs.items())[:20]:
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
