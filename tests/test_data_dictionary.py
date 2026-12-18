"""Tests for src/data_dictionary.py."""
import pandas as pd
import pytest

from src.catalog import Catalog
from src.data_dictionary import generate_dictionary
from src.profiler import profile_all_tables, profile_table


@pytest.fixture
def star_schema_catalog():
    """A tiny customers+products+sales catalog for dictionary tests."""
    cat = Catalog()
    cat.register_table(
        "customers",
        pd.DataFrame({
            "customer_id": [1, 2, 3, 4],
            "name": ["Alice", "Bob", "Carol", "Dana"],
            "segment": ["SMB", "Enterprise", "SMB", "Consumer"],
            "region": ["NA", "EMEA", "APAC", "NA"],
        }),
        source_file="customers.csv",
    )
    cat.register_table(
        "products",
        pd.DataFrame({
            "product_id": [10, 20, 30],
            "name": ["Widget", "Gadget", "Gizmo"],
            "price": [9.99, 19.99, 29.99],
        }),
        source_file="products.csv",
    )
    cat.register_table(
        "sales",
        pd.DataFrame({
            "order_id": [1, 2, 3, 4, 5],
            "customer_id": [1, 1, 2, 3, 4],
            "product_id": [10, 20, 10, 30, 20],
            "quantity": [1, 2, 1, 3, 1],
        }),
        source_file="sales.csv",
    )
    yield cat
    cat.close()


class TestGenerateDictionary:
    def test_empty_profiles(self):
        md = generate_dictionary({})
        assert "# Data Dictionary" in md
        assert "No tables loaded" in md

    def test_includes_table_names(self, star_schema_catalog):
        profiles = profile_all_tables(star_schema_catalog)
        md = generate_dictionary(profiles)
        assert "## customers" in md
        assert "## products" in md
        assert "## sales" in md

    def test_overview_table_has_all_tables(self, star_schema_catalog):
        profiles = profile_all_tables(star_schema_catalog)
        md = generate_dictionary(profiles)
        # Overview section header + one row per table
        assert "## Overview" in md
        assert "`customers`" in md
        assert "`products`" in md
        assert "`sales`" in md

    def test_pk_badge_rendered(self, star_schema_catalog):
        profiles = profile_all_tables(star_schema_catalog)
        md = generate_dictionary(profiles)
        # 🔑 should appear next to PK column names in the per-table tables
        assert "🔑 customer_id" in md
        assert "🔑 product_id" in md
        assert "🔑 order_id" in md

    def test_grain_hints_present(self, star_schema_catalog):
        profiles = profile_all_tables(star_schema_catalog)
        md = generate_dictionary(profiles)
        assert "one row per customer" in md
        assert "one row per product" in md
        assert "one row per order" in md

    def test_low_cardinality_values_enumerated(self, star_schema_catalog):
        profiles = profile_all_tables(star_schema_catalog)
        md = generate_dictionary(profiles)
        # segment column (3 distinct values) should enumerate inline
        for seg in ("SMB", "Enterprise", "Consumer"):
            assert seg in md
        # region column (3 distinct in this fixture) should enumerate too
        for reg in ("NA", "EMEA", "APAC"):
            assert reg in md

    def test_source_file_present(self, star_schema_catalog):
        profiles = profile_all_tables(star_schema_catalog)
        md = generate_dictionary(profiles)
        assert "customers.csv" in md
        assert "products.csv" in md
        assert "sales.csv" in md

    def test_tables_sorted_alphabetically(self):
        cat = Catalog()
        try:
            cat.register_table("zebra", pd.DataFrame({"id": [1]}))
            cat.register_table("alpha", pd.DataFrame({"id": [1]}))
            cat.register_table("mango", pd.DataFrame({"id": [1]}))

            profiles = profile_all_tables(cat)
            md = generate_dictionary(profiles)

            # alpha should appear before mango which should appear before zebra
            alpha_pos = md.index("## alpha")
            mango_pos = md.index("## mango")
            zebra_pos = md.index("## zebra")
            assert alpha_pos < mango_pos < zebra_pos
        finally:
            cat.close()

    def test_duplicate_rows_flagged(self):
        cat = Catalog()
        try:
            # 2 duplicate rows
            cat.register_table(
                "dupes",
                pd.DataFrame({"x": [1, 1, 2, 2, 3], "y": ["a", "a", "b", "b", "c"]}),
            )
            profiles = profile_all_tables(cat)
            md = generate_dictionary(profiles)
            assert "Duplicate rows:" in md
        finally:
            cat.close()