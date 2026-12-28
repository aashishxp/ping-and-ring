"""Deterministic catalog, pricing, and knowledge-base tools for the BareONN agent."""

import asyncio
import json
from decimal import Decimal
from functools import lru_cache
from typing import Annotated, Any, Literal

from langchain_core.messages import ToolMessage
from langchain_core.tools import InjectedToolCallId, tool
from langgraph.types import Command
from pydantic import BaseModel, Field

from ping_and_ring.constants import BAREONN_KB_MANIFEST_PATH
from ping_and_ring.rag.vector_store import VectorStore
from ping_and_ring.utils.logger import get_logger

logger = get_logger(name="agent.tools")

_vector_store: VectorStore | None = None
_vector_store_lock = asyncio.Lock()


class CartItem(BaseModel):
    """Single SKU or bundle line item in an order quote request."""

    sku: str = Field(description="Product or bundle SKU (e.g., 'BON-HR-SHP-200' or 'BON-BND-HAIR').")
    quantity: int = Field(default=1, ge=1, description="Quantity of this SKU or bundle.")


@lru_cache(maxsize=1)
def load_kb_manifest() -> dict[str, Any]:
    """Load and cache the BareONN knowledge-base manifest JSON."""
    with BAREONN_KB_MANIFEST_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _to_number(value: Decimal) -> int | float:
    """Convert a Decimal to int when whole, otherwise float, preserving exactness."""
    normalized = value.normalize()
    if normalized == normalized.to_integral_value():
        return int(normalized)
    return float(normalized)


def _format_product(product: dict[str, Any], gst_percent: int) -> dict[str, Any]:
    """Format a product manifest entry for tool output."""
    return {
        "type": "product",
        "sku": product["sku"],
        "name": product["name"],
        "category": product["category"],
        "volume_ml": product["volume_ml"],
        "mrp_inr": product["mrp_inr"],
        "gst_included_percent": gst_percent,
        "packaging": product["packaging"],
        "fragrance_free": product["fragrance_free"],
        "sls_sles_free": product["sls_sles_free"],
        "silicone_free": product["silicone_free"],
        "vegan": product["vegan"],
        "allergen_flags": product["allergen_flags"],
    }


def _format_bundle(
    bundle: dict[str, Any],
    products_by_sku: dict[str, dict[str, Any]],
    gst_percent: int,
) -> dict[str, Any]:
    """Format a bundle manifest entry with included item details."""
    included_items = [
        {
            "sku": item_sku,
            "name": products_by_sku[item_sku]["name"],
            "mrp_inr": products_by_sku[item_sku]["mrp_inr"],
        }
        for item_sku in bundle["items"]
        if item_sku in products_by_sku
    ]
    return {
        "type": "bundle",
        "sku": bundle["sku"],
        "name": bundle["name"],
        "items": included_items,
        "total_mrp_inr": bundle["total_mrp_inr"],
        "bundle_price_inr": bundle["bundle_price_inr"],
        "savings_inr": bundle["savings_inr"],
        "gst_included_percent": gst_percent,
    }


async def _get_vector_store() -> VectorStore:
    """Lazily initialize and return the shared VectorStore instance."""
    global _vector_store
    if _vector_store is not None and _vector_store.store is not None:
        return _vector_store

    async with _vector_store_lock:
        if _vector_store is None:
            _vector_store = VectorStore()
        if _vector_store.store is None:
            await _vector_store.create_vector_store()
        return _vector_store


@tool
def lookup_product_or_bundle(query_or_sku: str) -> dict[str, Any]:
    """Look up BareONN products or routine bundles by SKU, name, or category.

    Returns exact MRP (inclusive of 18% GST), volume, packaging, fragrance-free status,
    allergen flags, and bundle savings from kb_manifest.json.
    """
    query = query_or_sku.strip()
    if not query:
        return {"found": False, "error": "Query or SKU cannot be empty."}

    manifest = load_kb_manifest()
    gst_percent = manifest["brand"]["gst_included_percent"]
    products = manifest["products"]
    bundles = manifest["bundles"]
    products_by_sku = {p["sku"]: p for p in products}

    q_lower = query.lower()

    # 1. Exact SKU match
    for product in products:
        if product["sku"].lower() == q_lower:
            return {"found": True, "matches": [_format_product(product, gst_percent)]}
    for bundle in bundles:
        if bundle["sku"].lower() == q_lower:
            return {"found": True, "matches": [_format_bundle(bundle, products_by_sku, gst_percent)]}

    # 2. Exact name match
    for product in products:
        if product["name"].lower() == q_lower:
            return {"found": True, "matches": [_format_product(product, gst_percent)]}
    for bundle in bundles:
        if bundle["name"].lower() == q_lower:
            return {"found": True, "matches": [_format_bundle(bundle, products_by_sku, gst_percent)]}

    # 3. Substring / token match across SKU, name, and category
    matches: list[dict[str, Any]] = []
    for product in products:
        searchable = f"{product['sku']} {product['name']} {product['category']}".lower()
        if q_lower in searchable:
            matches.append(_format_product(product, gst_percent))
    for bundle in bundles:
        searchable = f"{bundle['sku']} {bundle['name']}".lower()
        if q_lower in searchable:
            matches.append(_format_bundle(bundle, products_by_sku, gst_percent))

    if matches:
        return {"found": True, "matches": matches}

    return {
        "found": False,
        "query": query_or_sku,
        "available_product_skus": [p["sku"] for p in products],
        "available_bundle_skus": [b["sku"] for b in bundles],
    }


def _evaluate_promo(
    promo_code: str,
    standalone_subtotal: Decimal,
    payment_method: str,
    is_first_order: bool,
    promo_codes: list[dict[str, Any]],
) -> tuple[bool, Decimal, str]:
    """Evaluate promo eligibility and compute exact unrounded discount."""
    code_upper = promo_code.strip().upper()
    promo = next((p for p in promo_codes if p["code"].upper() == code_upper), None)
    if promo is None:
        return False, Decimal("0"), f"Unknown promo code '{promo_code}'."

    if not promo.get("applies_to_bundles", False) and standalone_subtotal <= 0:
        return False, Decimal("0"), f"Promo code '{code_upper}' does not apply to bundles."

    if promo.get("first_order_only") and not is_first_order:
        return False, Decimal("0"), f"Promo code '{code_upper}' is valid on first orders only."

    if promo.get("prepaid_only") and payment_method != "prepaid":
        return False, Decimal("0"), f"Promo code '{code_upper}' is valid on prepaid orders only."

    min_cart = Decimal(str(promo["min_cart_inr"]))
    if standalone_subtotal < min_cart:
        return (
            False,
            Decimal("0"),
            f"Promo code '{code_upper}' requires a minimum eligible standalone subtotal of ₹{min_cart} "
            f"(current standalone subtotal: ₹{_to_number(standalone_subtotal)}).",
        )

    raw_discount = standalone_subtotal * Decimal(str(promo["discount_percent"])) / Decimal("100")
    max_discount = Decimal(str(promo["max_discount_inr"]))
    discount = min(raw_discount, max_discount)
    return True, discount, f"Promo code '{code_upper}' applied."


@tool
def calculate_order_quote(
    items: list[CartItem],
    promo_code: str | None = None,
    payment_method: Literal["prepaid", "cod"] = "prepaid",
    is_first_order: bool = False,
    store_credit_inr: float = 0.0,
) -> dict[str, Any]:
    """Deterministically calculate an order quote from kb_manifest.json pricing, promo, shipping, and COD rules.

    Args:
        items: List of cart items, each with 'sku' and 'quantity'.
        promo_code: Optional promo code (e.g., 'BARE10' or 'PREPAID5').
        payment_method: 'prepaid' or 'cod'.
        is_first_order: Whether this is the customer's first BareONN order.
        store_credit_inr: Optional BareONN Store Credit amount (INR) to apply at the end.
    """
    if not items:
        return {"eligible": False, "error": "Cart cannot be empty."}
    if store_credit_inr < 0:
        return {"eligible": False, "error": "store_credit_inr cannot be negative."}

    method = payment_method.strip().lower()
    if method not in {"prepaid", "cod"}:
        return {"eligible": False, "error": f"Unsupported payment_method '{payment_method}'. Use 'prepaid' or 'cod'."}

    manifest = load_kb_manifest()
    fees = manifest["fees_and_thresholds"]
    products_by_sku = {p["sku"].upper(): p for p in manifest["products"]}
    bundles_by_sku = {b["sku"].upper(): b for b in manifest["bundles"]}

    standalone_subtotal = Decimal("0")
    bundle_subtotal = Decimal("0")
    bundle_savings = Decimal("0")
    line_items: list[dict[str, Any]] = []
    bulk_skus: list[dict[str, Any]] = []
    bulk_min = fees["bulk_order_min_units_per_sku"]

    for raw_item in items:
        item = raw_item if isinstance(raw_item, CartItem) else CartItem.model_validate(raw_item)
        sku_upper = item.sku.strip().upper()
        qty = item.quantity

        if sku_upper in products_by_sku:
            product = products_by_sku[sku_upper]
            unit_price = Decimal(str(product["mrp_inr"]))
            line_total = unit_price * qty
            standalone_subtotal += line_total
            line_items.append(
                {
                    "sku": product["sku"],
                    "name": product["name"],
                    "type": "product",
                    "quantity": qty,
                    "unit_price_inr": product["mrp_inr"],
                    "line_total_inr": _to_number(line_total),
                }
            )
            if qty >= bulk_min:
                bulk_skus.append({"sku": product["sku"], "quantity": qty})
        elif sku_upper in bundles_by_sku:
            bundle = bundles_by_sku[sku_upper]
            unit_price = Decimal(str(bundle["bundle_price_inr"]))
            line_total = unit_price * qty
            bundle_subtotal += line_total
            bundle_savings += Decimal(str(bundle["savings_inr"])) * qty
            line_items.append(
                {
                    "sku": bundle["sku"],
                    "name": bundle["name"],
                    "type": "bundle",
                    "quantity": qty,
                    "unit_price_inr": bundle["bundle_price_inr"],
                    "line_total_inr": _to_number(line_total),
                    "bundle_savings_inr": bundle["savings_inr"] * qty,
                }
            )
            if qty >= bulk_min:
                bulk_skus.append({"sku": bundle["sku"], "quantity": qty})
        else:
            return {"eligible": False, "error": f"Unknown SKU '{item.sku}'."}

    cart_subtotal = standalone_subtotal + bundle_subtotal

    promo_applied = False
    promo_discount = Decimal("0")
    promo_message = "No promo code provided."
    if promo_code and promo_code.strip():
        promo_applied, promo_discount, promo_message = _evaluate_promo(
            promo_code=promo_code,
            standalone_subtotal=standalone_subtotal,
            payment_method=method,
            is_first_order=is_first_order,
            promo_codes=manifest["promo_codes"],
        )

    subtotal_after_promo = cart_subtotal - promo_discount

    shipping_fee = Decimal("0")
    cod_fee = Decimal("0")
    high_value_cod_verification = False

    if method == "prepaid":
        free_min = Decimal(str(fees["free_prepaid_shipping_min_inr"]))
        if subtotal_after_promo < free_min:
            shipping_fee = Decimal(str(fees["prepaid_shipping_fee_below_min_inr"]))
    else:
        if store_credit_inr > 0:
            return {
                "eligible": False,
                "error": "BareONN Store Credit cannot be combined with Cash on Delivery (COD).",
            }
        cod_min = Decimal(str(fees["cod_min_cart_inr"]))
        cod_max = Decimal(str(fees["cod_max_cart_inr"]))
        if subtotal_after_promo < cod_min or subtotal_after_promo > cod_max:
            return {
                "eligible": False,
                "error": (
                    f"COD is eligible only for net order values between ₹{cod_min} and ₹{cod_max} "
                    f"(current net value: ₹{_to_number(subtotal_after_promo)})."
                ),
            }
        cod_fee = Decimal(str(fees["cod_flat_all_inclusive_fee_inr"]))
        high_value_cod_verification = subtotal_after_promo > Decimal(str(fees["cod_high_value_verification_above_inr"]))

    total_before_store_credit = subtotal_after_promo + shipping_fee + cod_fee
    requested_credit = Decimal(str(store_credit_inr))
    store_credit_applied = min(requested_credit, total_before_store_credit)
    amount_payable = total_before_store_credit - store_credit_applied

    quote: dict[str, Any] = {
        "eligible": True,
        "currency": manifest["brand"]["currency"],
        "gst_included_percent": manifest["brand"]["gst_included_percent"],
        "payment_method": method,
        "items": line_items,
        "standalone_subtotal_inr": _to_number(standalone_subtotal),
        "bundle_subtotal_inr": _to_number(bundle_subtotal),
        "bundle_savings_inr": _to_number(bundle_savings),
        "cart_subtotal_inr": _to_number(cart_subtotal),
        "promo_code": promo_code.strip().upper() if promo_code and promo_code.strip() else None,
        "promo_applied": promo_applied,
        "promo_message": promo_message,
        "promo_discount_inr": _to_number(promo_discount),
        "subtotal_after_promo_inr": _to_number(subtotal_after_promo),
        "shipping_fee_inr": _to_number(shipping_fee),
        "cod_fee_inr": _to_number(cod_fee),
        "total_before_store_credit_inr": _to_number(total_before_store_credit),
        "store_credit_applied_inr": _to_number(store_credit_applied),
        "amount_payable_inr": _to_number(amount_payable),
    }

    if method == "cod":
        quote["high_value_cod_verification_required"] = high_value_cod_verification
    if bulk_skus:
        quote["bulk_order_warning"] = True
        quote["bulk_skus"] = bulk_skus

    return quote


@tool
async def search_knowledge_base(query: str, doc_type: str | None = None) -> list[dict[str, Any]]:
    """Search the BareONN policy and product knowledge base using semantic similarity.

    Args:
        query: Natural-language search query.
        doc_type: Optional document type filter (e.g., 'general', 'policy', 'returns', 'order', 'product', 'human_escalation').
    """
    store = await _get_vector_store()
    results = await store.search_documents(query=query, doc_type=doc_type)
    return [
        {
            "content": doc.page_content,
            "metadata": doc.metadata,
            "score": score,
        }
        for doc, score in results
    ]


def build_channel_transfer_command(
    target_channel: Literal["ping", "ring"],
    reason: str,
    tool_call_id: str,
) -> Command:
    """Build a parent-graph Command to switch channels and hand off to the target sub-agent."""
    target_node = "ring_agent" if target_channel == "ring" else "ping_agent"
    return Command(
        goto=target_node,
        update={
            "channel": target_channel,
            "messages": [
                ToolMessage(
                    content=f"Transferred conversation to {target_channel} channel. Reason: {reason}",
                    tool_call_id=tool_call_id,
                )
            ],
        },
        graph=Command.PARENT,
    )


@tool
def escalate_to_human_agent(
    reason: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Escalate the active conversation directly to a human support agent.

    Use this when the customer requests a human representative, needs a policy exception or
    goodwill credit beyond the ₹0 AI limit, or has an issue that requires human intervention.
    """
    return Command(
        goto="human_escalation",
        update={
            "messages": [
                ToolMessage(
                    content=f"Escalating conversation to a human agent. Reason: {reason}",
                    tool_call_id=tool_call_id,
                )
            ],
        },
        graph=Command.PARENT,
    )
