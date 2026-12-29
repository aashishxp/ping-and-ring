"""Deterministic catalog, pricing, knowledge-base, and PostgreSQL support tools for BareONN."""

import asyncio
import json
import re
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import Annotated, Any, Literal

from langchain_core.messages import ToolMessage
from langchain_core.tools import InjectedToolCallId, tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from ping_and_ring.agent.schema import ChannelHandoffSummary, ChannelType, CustomerVerification
from ping_and_ring.constants import BAREONN_KB_MANIFEST_PATH
from ping_and_ring.db.postgres import PostgresDatabase
from ping_and_ring.rag.vector_store import VectorStore
from ping_and_ring.utils.logger import get_logger

logger = get_logger(name="agent.tools")


# ==============================================================================
# 1. Input Schemas & Shared Utilities
# ==============================================================================


class CartItem(BaseModel):
    """Single SKU or bundle line item in an order quote request."""

    sku: str = Field(description="Product or bundle SKU (e.g., 'BON-HR-SHP-200' or 'BON-BND-HAIR').")
    quantity: int = Field(default=1, ge=1, description="Quantity of this SKU or bundle.")


def _to_number(value: Decimal) -> int | float:
    """Convert a Decimal to int when whole, otherwise float, preserving exactness."""
    normalized = value.normalize()
    if normalized == normalized.to_integral_value():
        return int(normalized)
    return float(normalized)


def _normalize_indian_mobile(phone: str | None) -> str | None:
    """Strip formatting and country code (+91/0) to return a canonical 10-digit Indian mobile."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone.strip())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if re.fullmatch(r"[6-9]\d{9}", digits) else None


def _generate_id(prefix: str) -> str:
    """Generate a compact 5-digit prefixed identifier (e.g., TKT-48291)."""
    return f"{prefix}-{secrets.randbelow(90000) + 10000}"


def _business_days_between(start: datetime, end: datetime) -> int:
    """Count Mon-Sat business days elapsed between two datetimes (BareONN Mon-Sat calendar)."""
    start_date = start.astimezone(UTC).date()
    end_date = end.astimezone(UTC).date()
    if end_date <= start_date:
        return 0
    days = 0
    cur = start_date + timedelta(days=1)
    while cur <= end_date:
        if cur.weekday() != 6:  # Exclude Sunday
            days += 1
        cur += timedelta(days=1)
    return days


# ==============================================================================
# 2. Infrastructure / Resource Manager
# ==============================================================================


class DatabaseSessionManager:
    """Manages lazy, thread-safe initialization of PostgreSQL SQL and VectorStore connections."""

    _sql_engine: AsyncEngine | None = None
    _sql_lock = asyncio.Lock()
    _vector_store: VectorStore | None = None
    _vector_lock = asyncio.Lock()

    @classmethod
    async def get_sql_engine(cls) -> AsyncEngine:
        """Return the shared SQLAlchemy AsyncEngine."""
        if cls._sql_engine is not None:
            return cls._sql_engine
        async with cls._sql_lock:
            if cls._sql_engine is None:
                cls._sql_engine = PostgresDatabase().get_sql_engine()
            return cls._sql_engine

    @classmethod
    async def get_vector_store(cls) -> VectorStore:
        """Return the shared initialized VectorStore instance."""
        if cls._vector_store is not None and cls._vector_store.store is not None:
            return cls._vector_store
        async with cls._vector_lock:
            if cls._vector_store is None:
                cls._vector_store = VectorStore()
            if cls._vector_store.store is None:
                await cls._vector_store.create_vector_store()
            return cls._vector_store

    @classmethod
    async def dispose(cls) -> None:
        """Dispose the shared SQL engine if initialized."""
        if cls._sql_engine is not None:
            await cls._sql_engine.dispose()
            cls._sql_engine = None


# ==============================================================================
# 3. Domain Services (Ordered Chronologically by Customer Journey)
# ==============================================================================


class CatalogAndPricingService:
    """Tier 0 catalog lookup and deterministic order quote calculation from kb_manifest.json."""

    @staticmethod
    @lru_cache(maxsize=1)
    def load_manifest() -> dict[str, Any]:
        """Load and cache the BareONN knowledge-base manifest JSON."""
        with BAREONN_KB_MANIFEST_PATH.open("r", encoding="utf-8") as f:
            return json.load(f)

    @classmethod
    def lookup(cls, query_or_sku: str) -> dict[str, Any]:
        """Search products and routine bundles by exact SKU, exact name, or substring."""
        query = query_or_sku.strip()
        if not query:
            return {"found": False, "error": "Query or SKU cannot be empty."}

        manifest = cls.load_manifest()
        gst_percent = manifest["brand"]["gst_included_percent"]
        products = manifest["products"]
        bundles = manifest["bundles"]
        products_by_sku = {p["sku"]: p for p in products}
        q_lower = query.lower()

        for product in products:
            if product["sku"].lower() == q_lower or product["name"].lower() == q_lower:
                return {"found": True, "matches": [cls._format_product(product, gst_percent)]}
        for bundle in bundles:
            if bundle["sku"].lower() == q_lower or bundle["name"].lower() == q_lower:
                return {"found": True, "matches": [cls._format_bundle(bundle, products_by_sku, gst_percent)]}

        matches: list[dict[str, Any]] = []
        for product in products:
            if q_lower in f"{product['sku']} {product['name']} {product['category']}".lower():
                matches.append(cls._format_product(product, gst_percent))
        for bundle in bundles:
            if q_lower in f"{bundle['sku']} {bundle['name']}".lower():
                matches.append(cls._format_bundle(bundle, products_by_sku, gst_percent))

        if matches:
            return {"found": True, "matches": matches}

        return {
            "found": False,
            "query": query_or_sku,
            "available_product_skus": [p["sku"] for p in products],
            "available_bundle_skus": [b["sku"] for b in bundles],
        }

    @classmethod
    def calculate_quote(
        cls,
        items: list[CartItem],
        promo_code: str | None = None,
        payment_method: Literal["prepaid", "cod"] = "prepaid",
        is_first_order: bool = False,
        store_credit_inr: float = 0.0,
    ) -> dict[str, Any]:
        """Calculate an exact order quote with promos, shipping, COD rules, and Store Credit."""
        if not items:
            return {"eligible": False, "error": "Cart cannot be empty."}
        if store_credit_inr < 0:
            return {"eligible": False, "error": "store_credit_inr cannot be negative."}

        method = payment_method.strip().lower()
        if method not in {"prepaid", "cod"}:
            return {
                "eligible": False,
                "error": f"Unsupported payment_method '{payment_method}'. Use 'prepaid' or 'cod'.",
            }

        manifest = cls.load_manifest()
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
                line_total = Decimal(str(product["mrp_inr"])) * qty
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
                line_total = Decimal(str(bundle["bundle_price_inr"])) * qty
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
        promo_applied, promo_discount, promo_message = (
            cls._evaluate_promo(
                promo_code=promo_code,
                standalone_subtotal=standalone_subtotal,
                payment_method=method,
                is_first_order=is_first_order,
                promo_codes=manifest["promo_codes"],
            )
            if promo_code and promo_code.strip()
            else (False, Decimal("0"), "No promo code provided.")
        )

        subtotal_after_promo = cart_subtotal - promo_discount
        shipping_fee = Decimal("0")
        cod_fee = Decimal("0")
        high_value_cod_verification = False

        if method == "prepaid":
            if subtotal_after_promo < Decimal(str(fees["free_prepaid_shipping_min_inr"])):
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
            high_value_cod_verification = subtotal_after_promo > Decimal(
                str(fees["cod_high_value_verification_above_inr"])
            )

        total_before_credit = subtotal_after_promo + shipping_fee + cod_fee
        store_credit_applied = min(Decimal(str(store_credit_inr)), total_before_credit)
        amount_payable = total_before_credit - store_credit_applied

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
            "total_before_store_credit_inr": _to_number(total_before_credit),
            "store_credit_applied_inr": _to_number(store_credit_applied),
            "amount_payable_inr": _to_number(amount_payable),
        }
        if method == "cod":
            quote["high_value_cod_verification_required"] = high_value_cod_verification
        if bulk_skus:
            quote["bulk_order_warning"] = True
            quote["bulk_skus"] = bulk_skus
        return quote

    @staticmethod
    def _evaluate_promo(
        promo_code: str,
        standalone_subtotal: Decimal,
        payment_method: str,
        is_first_order: bool,
        promo_codes: list[dict[str, Any]],
    ) -> tuple[bool, Decimal, str]:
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
        return True, min(raw_discount, Decimal(str(promo["max_discount_inr"]))), f"Promo code '{code_upper}' applied."

    @staticmethod
    def _format_product(product: dict[str, Any], gst_percent: int) -> dict[str, Any]:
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

    @staticmethod
    def _format_bundle(
        bundle: dict[str, Any], products_by_sku: dict[str, dict[str, Any]], gst_percent: int
    ) -> dict[str, Any]:
        included_items = [
            {"sku": s, "name": products_by_sku[s]["name"], "mrp_inr": products_by_sku[s]["mrp_inr"]}
            for s in bundle["items"]
            if s in products_by_sku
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


class KnowledgeBaseService:
    """Tier 0 semantic search over BareONN policy and product documents."""

    @staticmethod
    async def search(query: str, doc_type: str | None = None) -> list[dict[str, Any]]:
        store = await DatabaseSessionManager.get_vector_store()
        results = await store.search_documents(query=query, doc_type=doc_type)
        return [{"content": doc.page_content, "metadata": doc.metadata, "score": score} for doc, score in results]


class CustomerVerificationService:
    """Enforces Doc 06 Three-Tier Verification, PII gating, and 2-attempt lockout."""

    @staticmethod
    def current_verification(state: dict[str, Any] | None) -> CustomerVerification:
        """Parse CustomerVerification from agent state, returning defaults if absent."""
        return CustomerVerification.model_validate((state or {}).get("verification") or {})

    @classmethod
    def require_tier2(cls, state: dict[str, Any] | None) -> tuple[CustomerVerification, dict[str, Any] | None]:
        """Validate that the session is unlocked and verified at Tier 2."""
        current = cls.current_verification(state)
        if current.is_locked_out:
            return current, {
                "success": False,
                "is_locked_out": True,
                "error": "Verification is locked after 2 consecutive failed attempts. Please contact support@bareonn.in.",
            }
        if current.tier < 2 or not current.verified_user_id:
            return current, {
                "success": False,
                "verification_required": True,
                "required_tier": 2,
                "error": (
                    "Tier 2 verification required for this action. "
                    "Please verify with Order ID (BO-XXXXXX) AND registered mobile number or email."
                ),
            }
        return current, None

    @classmethod
    async def verify_tier1(
        cls,
        state: dict[str, Any],
        tool_call_id: str,
        order_id: str | None = None,
        phone: str | None = None,
    ) -> Command:
        """Verify customer at Tier 1 using Order ID OR registered 10-digit mobile."""
        current = cls.current_verification(state)
        if current.is_locked_out:
            return cls._locked_command(tool_call_id)

        clean_order_id = order_id.strip().upper() if order_id and order_id.strip() else None
        clean_phone = _normalize_indian_mobile(phone) if phone and phone.strip() else None
        if not clean_order_id and not clean_phone:
            return cls._message_command(
                tool_call_id,
                {"verified": False, "error": "Provide a valid Order ID (BO-XXXXXX) or 10-digit Indian mobile number."},
            )

        engine = await DatabaseSessionManager.get_sql_engine()
        async with engine.connect() as conn:
            if clean_order_id:
                row = (
                    (
                        await conn.execute(
                            text(
                                """
                            SELECT o.order_id, o.user_id, u.full_name
                            FROM processed.orders o
                            JOIN processed.users u ON u.user_id = o.user_id
                            WHERE UPPER(o.order_id) = :order_id
                            """
                            ),
                            {"order_id": clean_order_id},
                        )
                    )
                    .mappings()
                    .first()
                )
            else:
                row = (
                    (
                        await conn.execute(
                            text(
                                """
                            SELECT u.user_id, u.full_name,
                                   (SELECT o.order_id FROM processed.orders o WHERE o.user_id = u.user_id ORDER BY o.created_at DESC LIMIT 1) AS order_id
                            FROM processed.users u
                            WHERE u.phone = :phone
                            """
                            ),
                            {"phone": clean_phone},
                        )
                    )
                    .mappings()
                    .first()
                )

        if not row:
            return cls._record_failure(current, tool_call_id, "No matching order or registered mobile number found.")

        updated = current.model_copy(
            update={
                "tier": max(current.tier, 1),
                "verified_user_id": row["user_id"],
                "verified_order_id": row["order_id"] or current.verified_order_id,
                "failed_attempts": 0,
                "is_locked_out": False,
            }
        )
        return Command(
            update={
                "verification": updated.model_dump(),
                "messages": [
                    ToolMessage(
                        content=json.dumps(
                            {
                                "verified": True,
                                "tier": updated.tier,
                                "customer_name": row["full_name"],
                                "verified_order_id": updated.verified_order_id,
                            }
                        ),
                        tool_call_id=tool_call_id,
                    )
                ],
            }
        )

    @classmethod
    async def verify_tier2(
        cls,
        state: dict[str, Any],
        tool_call_id: str,
        order_id: str,
        phone: str | None = None,
        email: str | None = None,
    ) -> Command:
        """Verify customer at Tier 2 using Order ID AND registered mobile or email."""
        current = cls.current_verification(state)
        if current.is_locked_out:
            return cls._locked_command(tool_call_id)

        clean_order_id = order_id.strip().upper() if order_id else ""
        clean_phone = _normalize_indian_mobile(phone) if phone and phone.strip() else None
        clean_email = email.strip().lower() if email and email.strip() else None
        if not clean_order_id or (not clean_phone and not clean_email):
            return cls._message_command(
                tool_call_id,
                {
                    "verified": False,
                    "error": "Tier 2 verification requires Order ID AND a valid registered mobile number or email.",
                },
            )

        conditions = []
        params: dict[str, Any] = {"order_id": clean_order_id}
        if clean_phone:
            conditions.append("u.phone = :phone")
            params["phone"] = clean_phone
        if clean_email:
            conditions.append("LOWER(u.email) = :email")
            params["email"] = clean_email

        engine = await DatabaseSessionManager.get_sql_engine()
        async with engine.connect() as conn:
            row = (
                (
                    await conn.execute(
                        text(
                            f"""
                        SELECT o.order_id, o.user_id, u.full_name, u.phone, u.email
                        FROM processed.orders o
                        JOIN processed.users u ON u.user_id = o.user_id
                        WHERE UPPER(o.order_id) = :order_id AND ({" OR ".join(conditions)})
                        """
                        ),
                        params,
                    )
                )
                .mappings()
                .first()
            )

        if not row:
            return cls._record_failure(
                current, tool_call_id, "Order ID and registered mobile/email combination did not match."
            )

        updated = CustomerVerification(
            tier=2,
            verified_user_id=row["user_id"],
            verified_order_id=row["order_id"],
            phone=row["phone"],
            email=row["email"],
            failed_attempts=0,
            is_locked_out=False,
            otp_verified=current.otp_verified,
        )
        return Command(
            update={
                "verification": updated.model_dump(),
                "messages": [
                    ToolMessage(
                        content=json.dumps(
                            {
                                "verified": True,
                                "tier": 2,
                                "customer_name": row["full_name"],
                                "verified_order_id": row["order_id"],
                            }
                        ),
                        tool_call_id=tool_call_id,
                    )
                ],
            }
        )

    @staticmethod
    def _locked_command(tool_call_id: str) -> Command:
        return CustomerVerificationService._message_command(
            tool_call_id,
            {
                "verified": False,
                "is_locked_out": True,
                "error": (
                    "Account verification is locked after 2 consecutive failed attempts. "
                    "Please contact support from your registered mobile number or email support@bareonn.in."
                ),
            },
        )

    @staticmethod
    def _message_command(tool_call_id: str, payload: dict[str, Any]) -> Command:
        return Command(update={"messages": [ToolMessage(content=json.dumps(payload), tool_call_id=tool_call_id)]})

    @staticmethod
    def _record_failure(current: CustomerVerification, tool_call_id: str, reason: str) -> Command:
        attempts = current.failed_attempts + 1
        locked = attempts >= 2
        updated = current.model_copy(update={"failed_attempts": attempts, "is_locked_out": locked})
        payload: dict[str, Any] = {
            "verified": False,
            "tier": updated.tier,
            "failed_attempts": attempts,
            "is_locked_out": locked,
            "error": reason,
        }
        if locked:
            payload["lockout_message"] = (
                "Verification locked after 2 consecutive failed attempts. "
                "Please contact support from your registered mobile number or email support@bareonn.in."
            )
        return Command(
            update={
                "verification": updated.model_dump(),
                "messages": [ToolMessage(content=json.dumps(payload), tool_call_id=tool_call_id)],
            }
        )


class OrderSupportService:
    """Order status lookup (Tier 1+) and pre-dispatch cancellation / address edits (Tier 2)."""

    @staticmethod
    async def lookup_status(state: dict[str, Any], order_id: str | None = None) -> dict[str, Any]:
        """Look up live order status, courier, AWB, and items (PII masked below Tier 2)."""
        current = CustomerVerificationService.current_verification(state)
        if current.is_locked_out:
            return {
                "found": False,
                "is_locked_out": True,
                "error": "Verification is locked after 2 consecutive failed attempts.",
            }
        if current.tier < 1 or not current.verified_user_id:
            return {
                "found": False,
                "verification_required": True,
                "error": "Tier 1 verification required. Verify with Order ID (BO-XXXXXX) or registered 10-digit mobile first.",
            }

        target_order_id = order_id.strip().upper() if order_id and order_id.strip() else current.verified_order_id
        engine = await DatabaseSessionManager.get_sql_engine()
        async with engine.connect() as conn:
            if target_order_id:
                order_row = (
                    (
                        await conn.execute(
                            text(
                                """
                            SELECT o.*, u.full_name, u.store_credit_balance_inr
                            FROM processed.orders o
                            JOIN processed.users u ON u.user_id = o.user_id
                            WHERE UPPER(o.order_id) = :order_id AND o.user_id = :user_id
                            """
                            ),
                            {"order_id": target_order_id, "user_id": current.verified_user_id},
                        )
                    )
                    .mappings()
                    .first()
                )
            else:
                order_row = (
                    (
                        await conn.execute(
                            text(
                                """
                            SELECT o.*, u.full_name, u.store_credit_balance_inr
                            FROM processed.orders o
                            JOIN processed.users u ON u.user_id = o.user_id
                            WHERE o.user_id = :user_id
                            ORDER BY o.created_at DESC
                            LIMIT 1
                            """
                            ),
                            {"user_id": current.verified_user_id},
                        )
                    )
                    .mappings()
                    .first()
                )

            if not order_row:
                return {"found": False, "error": f"No order found for verified account matching '{target_order_id}'."}

            item_rows = (
                (
                    await conn.execute(
                        text(
                            """
                        SELECT sku, item_type, item_name, quantity, unit_price_inr, line_total_inr, batch_code
                        FROM processed.order_items
                        WHERE order_id = :order_id
                        ORDER BY id
                        """
                        ),
                        {"order_id": order_row["order_id"]},
                    )
                )
                .mappings()
                .all()
            )

            shipment_row = (
                (
                    await conn.execute(
                        text(
                            """
                        SELECT shipment_id, shipment_status, delivery_attempts, is_mdnr, latest_checkpoint, last_scan_at
                        FROM processed.shipments
                        WHERE order_id = :order_id
                        ORDER BY updated_at DESC
                        LIMIT 1
                        """
                        ),
                        {"order_id": order_row["order_id"]},
                    )
                )
                .mappings()
                .first()
            )

        shipping_addr = order_row["shipping_address"] or {}
        items = [
            {
                "sku": item["sku"],
                "item_type": item["item_type"],
                "item_name": item["item_name"],
                "quantity": item["quantity"],
                "unit_price_inr": float(item["unit_price_inr"]),
                "line_total_inr": float(item["line_total_inr"]),
                **({"batch_code": item["batch_code"]} if current.tier >= 2 else {}),
            }
            for item in item_rows
        ]
        result: dict[str, Any] = {
            "found": True,
            "verification_tier": current.tier,
            "order_id": order_row["order_id"],
            "customer_name": order_row["full_name"],
            "status": order_row["status"],
            "payment_method": order_row["payment_method"],
            "payment_status": order_row["payment_status"],
            "amount_payable_inr": float(order_row["amount_payable_inr"]),
            "courier_partner": order_row["courier_partner"],
            "awb_number": order_row["awb_number"],
            "delivery_zone": order_row["delivery_zone"],
            "delivery_city_state": f"{shipping_addr.get('city', '')}, {shipping_addr.get('state', '')}".strip(", "),
            "expected_delivery_date": str(order_row["expected_delivery_date"])
            if order_row["expected_delivery_date"]
            else None,
            "dispatched_at": order_row["dispatched_at"].isoformat() if order_row["dispatched_at"] else None,
            "delivered_at": order_row["delivered_at"].isoformat() if order_row["delivered_at"] else None,
            "items": items,
        }
        if shipment_row:
            is_p2_logistics = bool(shipment_row["is_mdnr"]) or shipment_row["shipment_status"] == "Lost in Transit"
            result["shipment"] = {
                "shipment_id": shipment_row["shipment_id"],
                "shipment_status": shipment_row["shipment_status"],
                "delivery_attempts": shipment_row["delivery_attempts"],
                "is_mdnr": bool(shipment_row["is_mdnr"]),
                "latest_checkpoint": shipment_row["latest_checkpoint"],
                "last_scan_at": shipment_row["last_scan_at"].isoformat() if shipment_row["last_scan_at"] else None,
            }
            result["p2_logistics_escalation_required"] = is_p2_logistics
        if current.tier >= 2:
            result["shipping_address"] = shipping_addr
            result["store_credit_used_inr"] = float(order_row["store_credit_used_inr"])
            result["store_credit_balance_inr"] = float(order_row["store_credit_balance_inr"])
        return result

    @staticmethod
    async def cancel_pre_dispatch(state: dict[str, Any], order_id: str | None = None) -> dict[str, Any]:
        """Cancel an order in 'Order Placed' status, voiding COD or initiating a prepaid refund."""
        current, err = CustomerVerificationService.require_tier2(state)
        if err:
            return err

        target_order_id = order_id.strip().upper() if order_id and order_id.strip() else current.verified_order_id
        if not target_order_id:
            return {"success": False, "error": "Order ID (BO-XXXXXX) is required."}

        engine = await DatabaseSessionManager.get_sql_engine()
        async with engine.begin() as conn:
            order_row = (
                (
                    await conn.execute(
                        text(
                            "SELECT * FROM processed.orders WHERE UPPER(order_id) = :order_id AND user_id = :user_id FOR UPDATE"
                        ),
                        {"order_id": target_order_id, "user_id": current.verified_user_id},
                    )
                )
                .mappings()
                .first()
            )

            if not order_row:
                return {"success": False, "error": f"No order '{target_order_id}' found for verified account."}
            if order_row["status"] != "Order Placed":
                return {
                    "success": False,
                    "order_id": order_row["order_id"],
                    "current_status": order_row["status"],
                    "error": (
                        f"Order {order_row['order_id']} is already in '{order_row['status']}' stage and cannot be "
                        "cancelled pre-dispatch. You may refuse delivery at the doorstep or request an unopened return after delivery."
                    ),
                }

            is_prepaid = order_row["payment_method"] == "prepaid"
            new_payment_status = "refunded" if is_prepaid else "voided"
            await conn.execute(
                text(
                    "UPDATE processed.orders SET status = 'Cancelled', payment_status = :ps, updated_at = now() WHERE order_id = :oid"
                ),
                {"ps": new_payment_status, "oid": order_row["order_id"]},
            )

            store_credit_used = Decimal(str(order_row["store_credit_used_inr"]))
            if store_credit_used > 0:
                await conn.execute(
                    text(
                        """
                        UPDATE processed.users
                        SET store_credit_balance_inr = store_credit_balance_inr + :credit,
                            store_credit_expires_at = GREATEST(COALESCE(store_credit_expires_at, now()), now() + interval '90 days'),
                            updated_at = now()
                        WHERE user_id = :user_id
                        """
                    ),
                    {"credit": store_credit_used, "user_id": current.verified_user_id},
                )

            refund_id: str | None = None
            prepaid_refund = Decimal(str(order_row["amount_payable_inr"])) if is_prepaid else Decimal("0")
            total_refund = prepaid_refund + store_credit_used
            if total_refund > 0:
                refund_id = _generate_id("RFD")
                await conn.execute(
                    text(
                        """
                        INSERT INTO processed.refunds (
                            refund_id, order_id, claim_id, user_id, destination,
                            prepaid_refund_inr, store_credit_restored_inr, total_refund_inr, status
                        ) VALUES (
                            :refund_id, :order_id, NULL, :user_id, :destination,
                            :prepaid_refund, :store_credit_restored, :total_refund, 'Initiated'
                        )
                        """
                    ),
                    {
                        "refund_id": refund_id,
                        "order_id": order_row["order_id"],
                        "user_id": current.verified_user_id,
                        "destination": "UPI" if is_prepaid else "Store_Credit",
                        "prepaid_refund": prepaid_refund,
                        "store_credit_restored": store_credit_used,
                        "total_refund": total_refund,
                    },
                )

        return {
            "success": True,
            "order_id": order_row["order_id"],
            "new_status": "Cancelled",
            "payment_status": new_payment_status,
            "cancellation_fee_inr": 0,
            "refund_id": refund_id,
            "prepaid_refund_inr": float(prepaid_refund),
            "store_credit_restored_inr": float(store_credit_used),
        }

    @staticmethod
    async def update_address_or_phone(
        state: dict[str, Any],
        order_id: str | None = None,
        line1: str | None = None,
        city: str | None = None,
        state_name: str | None = None,
        pincode: str | None = None,
        landmark: str | None = None,
        alternate_phone: str | None = None,
    ) -> dict[str, Any]:
        """Update shipping address or alternate phone per Doc 03 lifecycle rules."""
        current, err = CustomerVerificationService.require_tier2(state)
        if err:
            return err

        target_order_id = order_id.strip().upper() if order_id and order_id.strip() else current.verified_order_id
        if not target_order_id:
            return {"success": False, "error": "Order ID (BO-XXXXXX) is required."}

        clean_alt_phone = _normalize_indian_mobile(alternate_phone) if alternate_phone else None
        if alternate_phone and not clean_alt_phone:
            return {
                "success": False,
                "error": "Invalid alternate_phone. Provide a valid 10-digit Indian mobile number.",
            }

        registered_phone = _normalize_indian_mobile(current.phone) if current.phone else None
        if clean_alt_phone and registered_phone and clean_alt_phone == registered_phone:
            return {
                "success": False,
                "error": (
                    "alternate_phone matches the customer's already-registered primary mobile number. "
                    "Ask the customer for the new 10-digit mobile number they want to add."
                ),
            }

        engine = await DatabaseSessionManager.get_sql_engine()
        async with engine.begin() as conn:
            order_row = (
                (
                    await conn.execute(
                        text(
                            "SELECT order_id, status, shipping_address FROM processed.orders WHERE UPPER(order_id) = :oid AND user_id = :uid FOR UPDATE"
                        ),
                        {"oid": target_order_id, "uid": current.verified_user_id},
                    )
                )
                .mappings()
                .first()
            )

            if not order_row:
                return {"success": False, "error": f"No order '{target_order_id}' found for verified account."}

            status = order_row["status"]
            full_edit = any(v is not None for v in (line1, city, state_name, pincode))
            limited_edit = any(v is not None for v in (landmark, clean_alt_phone))
            if not full_edit and not limited_edit:
                return {"success": False, "error": "Provide at least one address or phone field to update."}

            if status == "Order Placed":
                pass
            elif status in {"Packed", "Dispatched", "In Transit"}:
                if full_edit:
                    return {
                        "success": False,
                        "order_id": order_row["order_id"],
                        "current_status": status,
                        "error": (
                            f"Order {order_row['order_id']} is in '{status}' stage. "
                            "Full address or pincode changes are locked; only landmark or alternate_phone can be updated."
                        ),
                    }
            else:
                return {
                    "success": False,
                    "order_id": order_row["order_id"],
                    "current_status": status,
                    "error": f"Address/phone edits are not allowed once an order is '{status}'.",
                }

            addr = dict(order_row["shipping_address"] or {})
            for key, val in (
                ("line1", line1),
                ("city", city),
                ("state", state_name),
                ("pincode", pincode),
                ("landmark", landmark),
            ):
                if val is not None:
                    addr[key] = val.strip()
            if clean_alt_phone is not None:
                addr["alternate_phone"] = clean_alt_phone

            await conn.execute(
                text(
                    "UPDATE processed.orders SET shipping_address = CAST(:addr AS jsonb), updated_at = now() WHERE order_id = :oid"
                ),
                {"addr": json.dumps(addr), "oid": order_row["order_id"]},
            )

        return {"success": True, "order_id": order_row["order_id"], "status": status, "updated_shipping_address": addr}


class ReturnsRefundsAndEscalationService:
    """Post-delivery returns/claims, refund SLA tracking, and P1/P2/P3 support ticket creation."""

    @staticmethod
    async def initiate_return_or_claim(
        state: dict[str, Any],
        sku: str,
        claim_type: Literal[
            "voluntary_return",
            "first_order_guarantee",
            "transit_damage",
            "missing_item",
            "wrong_item",
            "expiry_defect",
            "adverse_reaction",
        ],
        resolution_mode: Literal[
            "store_credit", "original_payment", "cod_payout_link", "free_replacement"
        ] = "store_credit",
        order_id: str | None = None,
        batch_code: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Validate Doc 01-04 eligibility windows and record a return or claim."""
        current, err = CustomerVerificationService.require_tier2(state)
        if err:
            return err

        target_order_id = order_id.strip().upper() if order_id and order_id.strip() else current.verified_order_id
        clean_sku = sku.strip().upper()
        if not target_order_id or not clean_sku:
            return {"success": False, "error": "Order ID and SKU are required."}

        fees = CatalogAndPricingService.load_manifest()["fees_and_thresholds"]
        engine = await DatabaseSessionManager.get_sql_engine()
        async with engine.begin() as conn:
            order_row = (
                (
                    await conn.execute(
                        text("SELECT * FROM processed.orders WHERE UPPER(order_id) = :oid AND user_id = :uid"),
                        {"oid": target_order_id, "uid": current.verified_user_id},
                    )
                )
                .mappings()
                .first()
            )

            if not order_row:
                return {"success": False, "error": f"No order '{target_order_id}' found for verified account."}
            if order_row["status"] != "Delivered" or not order_row["delivered_at"]:
                return {
                    "success": False,
                    "order_id": order_row["order_id"],
                    "error": f"Returns/claims apply only to Delivered orders (current status: '{order_row['status']}').",
                }

            item_row = (
                (
                    await conn.execute(
                        text(
                            "SELECT sku, batch_code FROM processed.order_items WHERE order_id = :oid AND UPPER(sku) = :sku LIMIT 1"
                        ),
                        {"oid": order_row["order_id"], "sku": clean_sku},
                    )
                )
                .mappings()
                .first()
            )
            if not item_row:
                return {"success": False, "error": f"SKU '{clean_sku}' was not found in order {order_row['order_id']}."}

            elapsed = datetime.now(UTC) - order_row["delivered_at"].astimezone(UTC)
            elapsed_hours = elapsed.total_seconds() / 3600.0
            elapsed_days = elapsed.total_seconds() / 86400.0

            window_error = ReturnsRefundsAndEscalationService._validate_claim_window(
                claim_type=claim_type,
                is_first_order=bool(order_row["is_first_order"]),
                elapsed_hours=elapsed_hours,
                elapsed_days=elapsed_days,
                fees=fees,
            )
            if window_error:
                return {"success": False, "error": window_error}

            pickup_fee = Decimal("0.00")
            if claim_type == "voluntary_return" and resolution_mode in {"original_payment", "cod_payout_link"}:
                pickup_fee = Decimal(str(fees["voluntary_return_reverse_pickup_fee_inr"]))

            claim_id = _generate_id("CLM")
            effective_batch = batch_code.strip() if batch_code and batch_code.strip() else item_row["batch_code"]
            await conn.execute(
                text(
                    """
                    INSERT INTO processed.returns_and_claims (
                        claim_id, order_id, user_id, sku, claim_type, status, resolution_mode,
                        reverse_pickup_fee_inr, batch_code, notes
                    ) VALUES (
                        :claim_id, :order_id, :user_id, :sku, :claim_type, 'Requested', :resolution_mode,
                        :pickup_fee, :batch_code, :notes
                    )
                    """
                ),
                {
                    "claim_id": claim_id,
                    "order_id": order_row["order_id"],
                    "user_id": current.verified_user_id,
                    "sku": item_row["sku"],
                    "claim_type": claim_type,
                    "resolution_mode": resolution_mode,
                    "pickup_fee": pickup_fee,
                    "batch_code": effective_batch,
                    "notes": notes,
                },
            )

        return {
            "success": True,
            "claim_id": claim_id,
            "order_id": order_row["order_id"],
            "sku": item_row["sku"],
            "claim_type": claim_type,
            "status": "Requested",
            "resolution_mode": resolution_mode,
            "reverse_pickup_fee_inr": float(pickup_fee),
            "p1_safety_escalation_required": claim_type == "adverse_reaction",
        }

    @staticmethod
    def _validate_claim_window(
        claim_type: str,
        is_first_order: bool,
        elapsed_hours: float,
        elapsed_days: float,
        fees: dict[str, Any],
    ) -> str | None:
        if claim_type in {"transit_damage", "missing_item", "wrong_item"}:
            max_h = fees["damage_missing_wrong_window_hours"]
            return (
                f"{claim_type} claims must be reported within {max_h} hours of delivery."
                if elapsed_hours > max_h
                else None
            )
        if claim_type == "first_order_guarantee" and not is_first_order:
            return "First-Order Satisfaction Guarantee applies only to a customer's first BareONN order."

        day_limits = {
            "voluntary_return": (
                "voluntary_return_window_days",
                "Voluntary returns are accepted within {d} calendar days of delivery.",
            ),
            "first_order_guarantee": (
                "first_order_guarantee_window_days",
                "First-Order Satisfaction Guarantee applies within {d} calendar days of delivery.",
            ),
            "expiry_defect": (
                "expiry_claim_window_days",
                "Expiry claims must be reported within {d} calendar days of delivery.",
            ),
            "adverse_reaction": (
                "adverse_reaction_refund_window_days",
                "Adverse reaction refund claims apply within {d} calendar days of delivery.",
            ),
        }
        fee_key, msg_tpl = day_limits[claim_type]
        max_d = fees[fee_key]
        return msg_tpl.format(d=max_d) if elapsed_days > max_d else None

    @staticmethod
    async def check_refund_status(state: dict[str, Any], order_id: str | None = None) -> dict[str, Any]:
        """Return refund records, UTR/ARN, and P2 Finance escalation flag (>7 business days)."""
        current, err = CustomerVerificationService.require_tier2(state)
        if err:
            return err

        target_order_id = order_id.strip().upper() if order_id and order_id.strip() else current.verified_order_id
        engine = await DatabaseSessionManager.get_sql_engine()
        async with engine.connect() as conn:
            query = (
                "SELECT * FROM processed.refunds WHERE user_id = :uid AND UPPER(order_id) = :oid ORDER BY initiated_at DESC"
                if target_order_id
                else "SELECT * FROM processed.refunds WHERE user_id = :uid ORDER BY initiated_at DESC"
            )
            params = {"uid": current.verified_user_id, **({"oid": target_order_id} if target_order_id else {})}
            rows = (await conn.execute(text(query), params)).mappings().all()

        delayed_threshold = CatalogAndPricingService.load_manifest()["fees_and_thresholds"][
            "delayed_refund_escalation_business_days_past_initiation"
        ]
        now = datetime.now(UTC)
        refunds = []
        any_p2 = False
        for r in rows:
            biz_days = _business_days_between(r["initiated_at"], now) if r["status"] in {"Initiated", "Delayed"} else 0
            is_delayed = r["status"] in {"Initiated", "Delayed"} and biz_days > delayed_threshold
            any_p2 = any_p2 or is_delayed
            refunds.append(
                {
                    "refund_id": r["refund_id"],
                    "order_id": r["order_id"],
                    "claim_id": r["claim_id"],
                    "destination": r["destination"],
                    "prepaid_refund_inr": float(r["prepaid_refund_inr"]),
                    "store_credit_restored_inr": float(r["store_credit_restored_inr"]),
                    "total_refund_inr": float(r["total_refund_inr"]),
                    "utr_or_arn": r["utr_or_arn"],
                    "status": r["status"],
                    "initiated_at": r["initiated_at"].isoformat(),
                    "completed_at": r["completed_at"].isoformat() if r["completed_at"] else None,
                    "business_days_since_initiation": biz_days,
                    "p2_finance_escalation_required": is_delayed,
                }
            )
        return {"found": len(refunds) > 0, "refunds": refunds, "p2_finance_escalation_required": any_p2}

    @staticmethod
    async def check_payment_status(state: dict[str, Any], order_id: str | None = None) -> dict[str, Any]:
        """Check payment transactions, failed payments (>5 business days), and double charges (Tier 2 required)."""
        current, err = CustomerVerificationService.require_tier2(state)
        if err:
            return err

        target_order_id = order_id.strip().upper() if order_id and order_id.strip() else None
        engine = await DatabaseSessionManager.get_sql_engine()
        async with engine.connect() as conn:
            predicates = ["user_id = :uid"]
            params: dict[str, Any] = {"uid": current.verified_user_id}
            if target_order_id:
                predicates.append("UPPER(order_id) = :oid")
                params["oid"] = target_order_id
            query = (
                f"SELECT * FROM processed.payment_transactions WHERE {' AND '.join(predicates)} "
                "ORDER BY attempted_at DESC"
            )
            rows = (await conn.execute(text(query), params)).mappings().all()

        failed_threshold = CatalogAndPricingService.load_manifest()["fees_and_thresholds"][
            "failed_payment_escalation_business_days"
        ]
        now = datetime.now(UTC)
        transactions = []
        any_p2 = False
        for r in rows:
            biz_days = _business_days_between(r["attempted_at"], now) if r["status"] in {"Failed", "Pending"} else 0
            is_delayed_failure = r["status"] in {"Failed", "Pending"} and biz_days > failed_threshold
            is_double = bool(r["is_double_charge"]) or r["status"] == "Double_Charged"
            p2_required = is_delayed_failure or is_double
            any_p2 = any_p2 or p2_required
            transactions.append(
                {
                    "transaction_id": r["transaction_id"],
                    "order_id": r["order_id"],
                    "gateway": r["gateway"],
                    "payment_method": r["payment_method"],
                    "amount_inr": float(r["amount_inr"]),
                    "status": r["status"],
                    "utr_or_gateway_ref": r["utr_or_gateway_ref"],
                    "is_double_charge": is_double,
                    "attempted_at": r["attempted_at"].isoformat(),
                    "settled_at": r["settled_at"].isoformat() if r["settled_at"] else None,
                    "business_days_since_attempt": biz_days,
                    "p2_finance_escalation_required": p2_required,
                }
            )
        return {"found": len(transactions) > 0, "transactions": transactions, "p2_finance_escalation_required": any_p2}

    @staticmethod
    async def create_ticket(
        state: dict[str, Any],
        priority: Literal["P1", "P2", "P3"],
        target_desk: Literal["Safety_OnCall_24x7", "Finance", "Logistics", "Human_Support", "Sales_Bulk"],
        summary: str,
        escalation_reason: str,
        order_id: str | None = None,
        key_points: list[str] | None = None,
    ) -> dict[str, Any]:
        """Persist a P1/P2/P3 support ticket (TKT-XXXXX) in processed.support_tickets."""
        current = CustomerVerificationService.current_verification(state)
        channel = state.get("channel", "ping")
        target_order_id = order_id.strip().upper() if order_id and order_id.strip() else current.verified_order_id

        sla_map = {
            "P1": "Immediate transfer during live hours or 24x7 On-Call Safety Specialist callback < 2 hours",
            "P2": "Within 4 business hours (or by 11:00 AM IST next business day if after hours)",
            "P3": (
                "Within 24 business hours"
                if target_desk == "Sales_Bulk"
                else "Immediate transfer during live hours (Mon-Sat 9 AM - 8 PM IST) or by 11:00 AM IST next business day"
            ),
        }
        sla_text = sla_map[priority]
        ticket_id = _generate_id("TKT")
        handoff_payload = {"summary": summary, "escalation_reason": escalation_reason, "key_points": key_points or []}

        engine = await DatabaseSessionManager.get_sql_engine()
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO processed.support_tickets (
                        ticket_id, user_id, order_id, priority, target_desk,
                        verification_tier, channel, status, sla_text, handoff_summary
                    ) VALUES (
                        :ticket_id, :user_id, :order_id, :priority, :target_desk,
                        :verification_tier, :channel, 'Open', :sla_text, CAST(:handoff_summary AS jsonb)
                    )
                    """
                ),
                {
                    "ticket_id": ticket_id,
                    "user_id": current.verified_user_id,
                    "order_id": target_order_id,
                    "priority": priority,
                    "target_desk": target_desk,
                    "verification_tier": current.tier,
                    "channel": channel,
                    "sla_text": sla_text,
                    "handoff_summary": json.dumps(handoff_payload),
                },
            )

        return {
            "created": True,
            "ticket_id": ticket_id,
            "priority": priority,
            "target_desk": target_desk,
            "verification_tier": current.tier,
            "order_id": target_order_id,
            "sla_text": sla_text,
        }


# ==============================================================================
# 4. LangChain Tool Entrypoints & Channel Handoff Helpers
# ==============================================================================

# --- Tier 0: Public Catalog, Pricing & Knowledge Base ---


@tool
def lookup_product_or_bundle(query_or_sku: str) -> dict[str, Any]:
    """Look up BareONN products or routine bundles by SKU, name, or category."""
    return CatalogAndPricingService.lookup(query_or_sku)


@tool
def calculate_order_quote(
    items: list[CartItem],
    promo_code: str | None = None,
    payment_method: Literal["prepaid", "cod"] = "prepaid",
    is_first_order: bool = False,
    store_credit_inr: float = 0.0,
) -> dict[str, Any]:
    """Deterministically calculate an order quote from kb_manifest.json pricing, promo, shipping, and COD rules."""
    return CatalogAndPricingService.calculate_quote(
        items=items,
        promo_code=promo_code,
        payment_method=payment_method,
        is_first_order=is_first_order,
        store_credit_inr=store_credit_inr,
    )


@tool
async def search_knowledge_base(query: str, doc_type: str | None = None) -> list[dict[str, Any]]:
    """Search the BareONN policy and product knowledge base using semantic similarity."""
    return await KnowledgeBaseService.search(query=query, doc_type=doc_type)


# --- Tier 1 & Tier 2: Customer Verification ---


@tool
async def verify_customer_tier1(
    tool_call_id: Annotated[str, InjectedToolCallId],
    state: Annotated[dict[str, Any], InjectedState],
    order_id: str | None = None,
    phone: str | None = None,
) -> Command:
    """Perform Tier 1 verification (Order Lookup) using Order ID (BO-XXXXXX) OR registered 10-digit mobile."""
    return await CustomerVerificationService.verify_tier1(
        state=state,
        tool_call_id=tool_call_id,
        order_id=order_id,
        phone=phone,
    )


@tool
async def verify_customer_tier2(
    order_id: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
    state: Annotated[dict[str, Any], InjectedState],
    phone: str | None = None,
    email: str | None = None,
) -> Command:
    """Perform Tier 2 verification (Account / Order Action) using Order ID AND registered mobile or email."""
    return await CustomerVerificationService.verify_tier2(
        state=state,
        tool_call_id=tool_call_id,
        order_id=order_id,
        phone=phone,
        email=email,
    )


# --- Order Lookup & Lifecycle Actions ---


@tool
async def lookup_order_status(
    state: Annotated[dict[str, Any], InjectedState],
    order_id: str | None = None,
) -> dict[str, Any]:
    """Look up live order status, courier, AWB tracking, and line items (Tier 1+ required; PII masked below Tier 2)."""
    return await OrderSupportService.lookup_status(state=state, order_id=order_id)


@tool
async def cancel_order_pre_dispatch(
    state: Annotated[dict[str, Any], InjectedState],
    order_id: str | None = None,
) -> dict[str, Any]:
    """Cancel an order pre-dispatch (allowed only when status is 'Order Placed'; Tier 2 required)."""
    return await OrderSupportService.cancel_pre_dispatch(state=state, order_id=order_id)


@tool
async def update_order_address_or_phone(
    state: Annotated[dict[str, Any], InjectedState],
    order_id: str | None = None,
    line1: str | None = None,
    city: str | None = None,
    state_name: str | None = None,
    pincode: str | None = None,
    landmark: str | None = None,
    alternate_phone: str | None = None,
) -> dict[str, Any]:
    """Update delivery address or alternate phone per Doc 03 lifecycle rules (Tier 2 required)."""
    return await OrderSupportService.update_address_or_phone(
        state=state,
        order_id=order_id,
        line1=line1,
        city=city,
        state_name=state_name,
        pincode=pincode,
        landmark=landmark,
        alternate_phone=alternate_phone,
    )


# --- Returns, Refunds & Human Escalation ---


@tool
async def initiate_return_or_claim(
    sku: str,
    claim_type: Literal[
        "voluntary_return",
        "first_order_guarantee",
        "transit_damage",
        "missing_item",
        "wrong_item",
        "expiry_defect",
        "adverse_reaction",
    ],
    state: Annotated[dict[str, Any], InjectedState],
    resolution_mode: Literal[
        "store_credit", "original_payment", "cod_payout_link", "free_replacement"
    ] = "store_credit",
    order_id: str | None = None,
    batch_code: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Initiate a return or claim for a delivered order after checking Doc 01-04 policy windows (Tier 2 required)."""
    return await ReturnsRefundsAndEscalationService.initiate_return_or_claim(
        state=state,
        sku=sku,
        claim_type=claim_type,
        resolution_mode=resolution_mode,
        order_id=order_id,
        batch_code=batch_code,
        notes=notes,
    )


@tool
async def check_refund_status(
    state: Annotated[dict[str, Any], InjectedState],
    order_id: str | None = None,
) -> dict[str, Any]:
    """Check refund status, split-payment breakdown, UTR/ARN, and P2 delayed-refund SLA (Tier 2 required)."""
    return await ReturnsRefundsAndEscalationService.check_refund_status(state=state, order_id=order_id)


@tool
async def check_payment_status(
    state: Annotated[dict[str, Any], InjectedState],
    order_id: str | None = None,
) -> dict[str, Any]:
    """Check payment transaction status, failed payments (>5 business days), and double charges (Tier 2 required)."""
    return await ReturnsRefundsAndEscalationService.check_payment_status(state=state, order_id=order_id)


@tool
async def create_support_ticket(
    priority: Literal["P1", "P2", "P3"],
    target_desk: Literal["Safety_OnCall_24x7", "Finance", "Logistics", "Human_Support", "Sales_Bulk"],
    summary: str,
    escalation_reason: str,
    state: Annotated[dict[str, Any], InjectedState],
    order_id: str | None = None,
    key_points: list[str] | None = None,
) -> dict[str, Any]:
    """Create a priority support ticket (TKT-XXXXX) in processed.support_tickets for human escalation."""
    return await ReturnsRefundsAndEscalationService.create_ticket(
        state=state,
        priority=priority,
        target_desk=target_desk,
        summary=summary,
        escalation_reason=escalation_reason,
        order_id=order_id,
        key_points=key_points,
    )


@tool
def escalate_to_human_agent(
    reason: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Escalate the active conversation directly to a human support agent."""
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


def build_channel_transfer_command(
    target_channel: ChannelType,
    reason: str,
    summary: str,
    tool_call_id: str,
    key_points: list[str] | None = None,
    state: dict[str, Any] | None = None,
) -> Command:
    """Build a parent-graph Command to switch channels with a structured handoff summary.

    Args:
        target_channel: Destination AI channel (``"ping"`` or ``"ring"``).
        reason: Brief reason for transferring channels.
        summary: Concise summary of the conversation and next step for the receiving agent.
        tool_call_id: LangChain tool call ID for the emitted ``ToolMessage``.
        key_points: Optional list of key IDs, SKUs, or context points to preserve.
        state: Optional injected graph state used to preserve verification tier and order ID.

    Returns:
        A parent-graph ``Command`` updating ``channel``, ``handoff_summary``, and ``messages``.
    """
    current_state = state or {}
    from_channel: ChannelType = "ping" if target_channel == "ring" else "ring"
    raw_channel = current_state.get("channel")
    if raw_channel in ("ping", "ring"):
        from_channel = raw_channel

    verification = CustomerVerificationService.current_verification(current_state)
    handoff = ChannelHandoffSummary(
        from_channel=from_channel,
        to_channel=target_channel,
        reason=reason,
        summary=summary,
        key_points=key_points or [],
        verification_tier=verification.tier,
        order_id=verification.verified_order_id,
    )

    target_node = "ring_agent" if target_channel == "ring" else "ping_agent"
    return Command(
        goto=target_node,
        update={
            "channel": target_channel,
            "handoff_summary": handoff.model_dump(),
            "messages": [
                ToolMessage(
                    content=f"Transferred conversation to {target_channel} channel. Reason: {reason}",
                    tool_call_id=tool_call_id,
                )
            ],
        },
        graph=Command.PARENT,
    )
