from __future__ import annotations

from eratos.research.metadata_inventory import (
    METADATA_INVENTORY,
    REQUIRED_FIELDS,
    inventory_counts_by_category,
    validate_inventory,
)


def test_metadata_inventory_validates() -> None:
    errors = validate_inventory()
    assert errors == [], errors


def test_metadata_inventory_non_empty() -> None:
    assert len(METADATA_INVENTORY) >= 100


def test_each_row_has_documented_schema() -> None:
    for row in METADATA_INVENTORY:
        for field in REQUIRED_FIELDS:
            assert field in row
            assert isinstance(row[field], str)
            assert row[field].strip() != ""


def test_inventory_counts_structure() -> None:
    summary = inventory_counts_by_category()
    assert summary["total_entries"] == len(METADATA_INVENTORY)
    assert set(summary["by_category"].keys())
    assert set(summary["by_availability"].keys()) <= {
        "available_now",
        "available_with_harvest",
        "available_with_integration",
        "speculative",
    }
