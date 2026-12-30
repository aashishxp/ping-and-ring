"""Automated validation and cross-document consistency tests for the BareONN Knowledge Base."""

import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from ping_and_ring.constants import (
    BAREONN_KB_DIR,
    BAREONN_KB_MANIFEST_PATH,
)

pytestmark = pytest.mark.skipif(
    not BAREONN_KB_MANIFEST_PATH.exists(),
    reason="BareONN KB not present locally; download from S3 first.",
)

REQUIRED_FRONTMATTER_KEYS: frozenset[str] = frozenset(
    {
        "doc_id",
        "policy_code",
        "title",
        "version",
        "effective_date",
        "category",
        "verification_tier_default",
        "applies_to_channels",
        "keywords",
    }
)

BAD_TEXT_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\\vec|\\pi|\\overline|\$\s*INR", "LaTeX/PDF math corruption detected"),
    (r"Page\s+\d+\s+of\s+\d+", "PDF page footer artifact detected"),
    (
        r"\b(?:MRP|price|fee|value|below|above|min|max|flat)\s+"
        r"(?:249|279|299|329|349|499|519|539|559|578|598|628|699|1,499|1,804|2,000|49|59|100|150)\b",
        "Potential missing Rupee symbol (₹) before currency amount",
    ),
    (r"\uFFFD", "UTF-8 replacement character found"),
)

DOC_IDS: tuple[str, ...] = tuple(f"DOC-0{i}" for i in range(7))


def parse_simple_frontmatter(block: str) -> dict[str, Any]:
    """Parse a simple YAML frontmatter block into a dictionary.

    Args:
        block: Raw text inside the ``---`` frontmatter delimiters.

    Returns:
        Dictionary mapping frontmatter keys to parsed string or list values.
    """
    data: dict[str, Any] = {}
    for line in block.strip().splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if val.startswith("[") and val.endswith("]"):
            data[key] = json.loads(val)
        elif val.startswith('"') and val.endswith('"'):
            data[key] = val[1:-1]
        else:
            data[key] = val
    return data


def extract_frontmatter(raw_markdown: str) -> dict[str, Any] | None:
    """Extract and parse YAML frontmatter from a Markdown document.

    Args:
        raw_markdown: Full UTF-8 Markdown file content.

    Returns:
        Parsed frontmatter dictionary, or ``None`` if no frontmatter block is found.
    """
    match = re.match(r"^---\n(.*?)\n---\n", raw_markdown, re.DOTALL)
    if match is None:
        return None
    return parse_simple_frontmatter(match.group(1))


@pytest.fixture(scope="session")
def kb_dir() -> Path:
    """Return the root BareONN KB directory path."""
    return BAREONN_KB_DIR


@pytest.fixture(scope="session")
def manifest_raw() -> str:
    """Read the raw text of ``kb_manifest.json``."""
    return BAREONN_KB_MANIFEST_PATH.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def manifest(manifest_raw: str) -> dict[str, Any]:
    """Parse ``kb_manifest.json`` into a dictionary."""
    return json.loads(manifest_raw)


@pytest.fixture(scope="session")
def kb_docs(manifest: dict[str, Any], kb_dir: Path) -> dict[str, str]:
    """Load all KB Markdown documents keyed by ``doc_id``."""
    docs: dict[str, str] = {}
    for entry in manifest["documents"]:
        doc_path = kb_dir / entry["file"]
        if doc_path.exists():
            docs[entry["doc_id"]] = doc_path.read_text(encoding="utf-8")
    return docs


# 1. Manifest Integrity


def test_manifest_brand_and_no_placeholders(manifest_raw: str, manifest: dict[str, Any]) -> None:
    """Verify manifest metadata, brand details, and absence of placeholders."""
    assert "PLACEHOLDER" not in manifest_raw.upper()
    assert bool(manifest.get("kb_version")), "Manifest kb_version must be non-empty"
    assert manifest["brand"]["support_phone"] == "+91-99999-99999"
    assert manifest["brand"]["grievance_officer"] == "Aashish Jaiswal"
    assert "400093" in manifest["brand"]["registered_address"]
    assert manifest["brand"]["cin"] == "U20237MH2026PTC000101"


# 2. Manifest Arithmetic & Goodwill Tiers


def test_manifest_skus_and_bundle_arithmetic(manifest: dict[str, Any]) -> None:
    """Verify SKU count, bundle MRP/savings arithmetic, and free shipping threshold."""
    sku_map = {p["sku"]: p for p in manifest["products"]}
    assert len(sku_map) == 6

    free_shipping_min = Decimal(str(manifest["fees_and_thresholds"]["free_prepaid_shipping_min_inr"]))
    for bundle in manifest["bundles"]:
        calc_mrp = sum((Decimal(str(sku_map[sku]["mrp_inr"])) for sku in bundle["items"]), Decimal("0"))
        total_mrp = Decimal(str(bundle["total_mrp_inr"]))
        bundle_price = Decimal(str(bundle["bundle_price_inr"]))
        savings = Decimal(str(bundle["savings_inr"]))

        assert calc_mrp == total_mrp, f"Bundle {bundle['name']} MRP mismatch"
        assert calc_mrp - bundle_price == savings, f"Bundle {bundle['name']} savings mismatch"
        assert bundle_price >= free_shipping_min, f"Bundle {bundle['name']} below free shipping threshold"


def test_goodwill_tiers_have_no_dead_zones(manifest: dict[str, Any]) -> None:
    """Verify goodwill authority tiers are contiguous with zero gaps."""
    goodwill = manifest["goodwill_authority_inr"]
    assert goodwill["ai_assistant"]["max"] == 0
    assert goodwill["tier_1_specialist"]["min"] == 1
    assert goodwill["tier_1_specialist"]["max"] == 150
    assert goodwill["senior_specialist_team_lead"]["min"] == 151
    assert goodwill["senior_specialist_team_lead"]["max"] == 500
    assert goodwill["mumbai_support_head"]["min"] == 501


# 3. Per-Document Frontmatter & Structure


@pytest.mark.parametrize("doc_id", DOC_IDS)
def test_document_exists_and_frontmatter_valid(
    doc_id: str,
    manifest: dict[str, Any],
    kb_dir: Path,
    kb_docs: dict[str, str],
) -> None:
    """Verify each KB document exists, has valid YAML frontmatter, and contains no placeholders."""
    entry = next(item for item in manifest["documents"] if item["doc_id"] == doc_id)
    assert (kb_dir / entry["file"]).exists(), f"Missing document file: {entry['file']}"

    raw = kb_docs[doc_id]
    assert "PLACEHOLDER" not in raw.upper()
    assert "+91-99999-99999" in raw

    frontmatter = extract_frontmatter(raw)
    assert frontmatter is not None, f"{doc_id}: Missing YAML frontmatter"
    missing_keys = REQUIRED_FRONTMATTER_KEYS - set(frontmatter.keys())
    assert not missing_keys, f"{doc_id}: Missing frontmatter keys {missing_keys}"
    assert frontmatter.get("version") == manifest.get("kb_version")
    assert frontmatter.get("doc_id") == entry["doc_id"]
    assert frontmatter.get("policy_code") == entry["policy_code"]


@pytest.mark.parametrize("doc_id", DOC_IDS)
def test_document_encoding_and_table_hygiene(doc_id: str, kb_docs: dict[str, str]) -> None:
    """Verify each KB document has no PDF/encoding corruption and consistent Markdown tables."""
    raw = kb_docs[doc_id]

    for pattern, description in BAD_TEXT_PATTERNS:
        matches = re.findall(pattern, raw)
        assert not matches, f"{doc_id}: {description} -> {matches[:3]}"

    in_table = False
    expected_cols: int | None = None
    for line_no, line in enumerate(raw.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            cols = len(stripped.split("|")[1:-1])
            if not in_table:
                in_table = True
                expected_cols = cols
            else:
                assert cols == expected_cols, f"{doc_id}:{line_no} table column mismatch ({cols} vs {expected_cols})"
        else:
            in_table = False
            expected_cols = None


# 4. Cross-Document Consistency & Completeness


def test_cross_document_policy_consistency(kb_docs: dict[str, str]) -> None:
    """Verify critical SLAs, fees, timelines, and legal details match across all documents."""
    assert "U20237MH2026PTC000101" in kb_docs["DOC-00"]
    assert (
        "Unit 402, Solitaire Logistics Park, MIDC Cross Road, Andheri East, Mumbai, Maharashtra 400093, India"
        in kb_docs["DOC-00"]
    )
    assert "Aashish Jaiswal" in kb_docs["DOC-00"]
    assert "Aashish Jaiswal" in kb_docs["DOC-06"]
    assert "₹151 to ₹500" in kb_docs["DOC-06"] and "Above ₹500" in kb_docs["DOC-06"]

    for doc_id in ("DOC-00", "DOC-04", "DOC-06"):
        assert "24x7" in kb_docs[doc_id] and "2 hours" in kb_docs[doc_id]
    for doc_id in ("DOC-01", "DOC-02", "DOC-05"):
        assert "all-inclusive" in kb_docs[doc_id] and "₹59" in kb_docs[doc_id]
    for doc_id in ("DOC-01", "DOC-03"):
        assert "48 business hours" in kb_docs[doc_id]
        assert "initiated within 24 business hours" in kb_docs[doc_id]
        assert "automatically disabled for 90 days" in kb_docs[doc_id]
    for doc_id in ("DOC-02", "DOC-06"):
        assert "7 business days" in kb_docs[doc_id] and "past initiation" in kb_docs[doc_id]
    for doc_id in ("DOC-02", "DOC-05"):
        assert "₹315" in kb_docs[doc_id] and "pro-rated" in kb_docs[doc_id].lower()


def test_document_completeness_and_worked_math(manifest: dict[str, Any], kb_docs: dict[str, str]) -> None:
    """Verify SKU coverage, INCI lists, edge-case rules, and worked INR calculation examples."""
    for product in manifest["products"]:
        assert product["sku"] in kb_docs["DOC-00"]
        assert product["sku"] in kb_docs["DOC-04"]

    assert kb_docs["DOC-04"].count("**Full INCI List:**") == 6
    assert "Hydrolyzed Wheat Protein" in kb_docs["DOC-04"]
    assert "Sweet Almond Oil" in kb_docs["DOC-04"]
    assert "100% Vegan" in kb_docs["DOC-04"]
    assert "100% Silicone-Free" in kb_docs["DOC-04"]
    assert "100% SLS/SLES-Free" in kb_docs["DOC-04"]

    assert "Missing Item from Multi-Item Order" in kb_docs["DOC-02"]
    assert "Adverse Skin or Scalp Reaction" in kb_docs["DOC-02"]
    assert "confirm your full name" in kb_docs["DOC-01"]
    assert "Via Website Chat:** Complete Tier 2 verification" in kb_docs["DOC-03"]
    assert "₹493" in kb_docs["DOC-05"] and "nearest whole rupee" in kb_docs["DOC-05"]
    assert "Mixed Carts" in kb_docs["DOC-05"]
    assert "Store Credit + COD Split Is Not Allowed" in kb_docs["DOC-05"]
    assert "fresh 90-day validity" in kb_docs["DOC-02"] and "fresh 90-day validity" in kb_docs["DOC-03"]
    assert "45 calendar days" in kb_docs["DOC-02"] and "45 calendar days" in kb_docs["DOC-04"]
    assert "DPDP Act" in kb_docs["DOC-06"] and "This call may be recorded" in kb_docs["DOC-06"]
    assert "Gudi Padwa" in kb_docs["DOC-01"] and "shipping-calendar" in kb_docs["DOC-01"]
    assert "My Account > Orders & Wallet" in kb_docs["DOC-00"]
    assert "My Account > Orders & Wallet" in kb_docs["DOC-05"]

    for token in ("₹519", "₹539", "₹559", "₹1,499", "19,000+", "18% GST", "Tier-3", "Grievance Officer"):
        assert token in kb_docs["DOC-00"]

    # Worked INR math examples referenced in policy docs
    assert round((Decimal("349") / Decimal("598")) * Decimal("539")) == 315
    assert round(Decimal("349") * Decimal("0.90")) == 314
    assert Decimal("548") - round(Decimal("548") * Decimal("0.10")) == Decimal("493")
    assert Decimal("539") - Decimal("349") - Decimal("49") == Decimal("141")
    assert Decimal("539") - Decimal("349") - Decimal("49") - Decimal("49") == Decimal("92")
    assert Decimal("299") - Decimal("49") - Decimal("49") == Decimal("201")
    assert Decimal("299") - Decimal("49") == Decimal("250")
