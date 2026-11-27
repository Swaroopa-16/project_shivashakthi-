import json
import re
from datetime import date, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Order
from .settings import AI_API_KEY, AI_API_URL, AI_MODEL
from .workflow import STAGES


def _order_context(order: Order) -> dict:
    return {
        "id": order.id,
        "client": order.client_name,
        "category": order.category,
        "stage": order.stage,
        "site": order.site_address,
        "due": order.estimated_completion_date.isoformat(),
        "specs": order.material_specs,
        "dimensions": order.dimensions,
    }


def _parse_measurements(message: str) -> dict:
    dimensions = re.findall(
        r"\b\d+(?:\.\d+)?\s*(?:mm|cm|m|ft|feet|in|inch|inches)?\s*[x×]\s*"
        r"\d+(?:\.\d+)?\s*(?:mm|cm|m|ft|feet|in|inch|inches)?"
        r"(?:\s*[x×]\s*\d+(?:\.\d+)?\s*(?:mm|cm|m|ft|feet|in|inch|inches)?)?\b",
        message,
        flags=re.IGNORECASE,
    )
    materials = re.findall(r"\b(?:SS\s*304|SS\s*316|stainless steel|mild steel|MS|GI|galvanized iron)\b", message, re.I)
    gauges = re.findall(r"\b\d+(?:\.\d+)?\s*(?:mm\s*)?(?:thick|thickness|gauge|ga)\b", message, re.I)
    quantities = re.findall(r"\b\d+\s*(?:nos?|sets?|pieces?|panels?)\b", message, re.I)
    product = next(
        (name for name in ("rolling shutter", "steel window", "collapsible gate", "railing", "staircase", "door", "truss")
         if name in message.lower()),
        None,
    )
    return {
        "product": product,
        "dimensions": dimensions,
        "material_specs": list(dict.fromkeys(materials + gauges)),
        "quantity": quantities[0] if quantities else None,
        "notes": message,
        "needs_review": not dimensions or not materials,
    }


def _mock_answer(message: str, mode: str, orders: list[Order]) -> str:
    if mode == "measurements":
        return json.dumps(_parse_measurements(message), indent=2)
    if mode == "draft":
        return (
            "Hello, here's a quick update on your fabrication order. "
            f"{message.strip()} Please reply if you have any questions. "
            "— Shiva Shakthi Engineering Works"
        )

    active = [order for order in orders if order.stage != STAGES[-1]]
    upcoming = sorted((order for order in active if order.estimated_completion_date <= date.today() + timedelta(days=14)),
                      key=lambda order: order.estimated_completion_date)
    query = message.lower()
    bottleneck = max(
        (stage for stage in STAGES[:-1]),
        key=lambda stage: sum(order.stage == stage for order in active),
        default=STAGES[0],
    )
    if any(word in query for word in ("bottleneck", "stuck", "delay", "slow")):
        count = sum(order.stage == bottleneck for order in active)
        return f"{bottleneck} currently has the most active work ({count} order{'s' if count != 1 else ''})."
    if any(word in query for word in ("delivery", "due", "upcoming", "next", "week")):
        if not upcoming:
            return "There are no active orders due in the next 14 days."
        return "Upcoming active orders (next 14 days): " + "; ".join(
            f"{o.id} · {o.category} · {o.client_name} · due {o.estimated_completion_date:%d %b}"
            for o in upcoming
        )
    matches = [
        order for order in orders
        if any(term in f"{order.id} {order.client_name} {order.category} {order.stage}".lower()
               for term in re.findall(r"[a-z0-9-]+", query) if len(term) > 2)
    ]
    if matches:
        return "\n".join(
            f"{o.id}: {o.client_name}'s {o.category} is at {o.stage}, estimated {o.estimated_completion_date:%d %b %Y}."
            for o in matches[:6]
        )
    return f"There are {len(active)} active and {len(orders) - len(active)} completed orders. The most common active stage is {bottleneck}."


async def respond(db: Session, message: str, mode: str) -> tuple[str, str]:
    orders = (
        list(db.scalars(select(Order).order_by(Order.estimated_completion_date)).all())
        if mode != "measurements" else []
    )
    context = [_order_context(order) for order in orders]
    if not AI_API_KEY:
        return _mock_answer(message, mode, orders), "mock"

    system_prompt = (
        "You are the operations copilot for Shiva Shakthi Engineering Works, a Bengaluru fabrication shop. "
        "Use only the supplied order data; say when information is missing. Do not invent order status or dates. "
        "For measurements, return a concise JSON object with product, dimensions, material_specs, quantity, and notes. "
        f"User request mode: {mode}.\nOrder data: {json.dumps(context)}"
    )
    payload = {
        "model": AI_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": message},
        ],
        "temperature": 0.3,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            AI_API_URL,
            headers={"Authorization": f"Bearer {AI_API_KEY}", "Content-Type": "application/json"},
            json=payload,
        )
    response.raise_for_status()
    data = response.json()
    return data["choices"][0]["message"]["content"], "ai"

