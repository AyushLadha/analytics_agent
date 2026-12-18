"""Tests for src/profiler.py."""
import pandas as pd
import pytest

from src.catalog import Catalog
from src.profiler import (
    ColumnProfile,
    TableProfile,
    _derive_grain,
    profile_all_tables,
    profile_column,
    profile_table,
)


# ---------------------------------------------------------------------------
# profile_column
# ---------------------------------------------------------------------------
class TestProfileColumn:
    def _make_catalog(self, df: pd.DataFrame, table: str = "t") -> Catalog:
        cat = Catalog()
        cat.register_table(table, df, source_file=f"{table}.csv")
        return cat

    def test_numeric_column_stats(self):
        df = pd.DataFrame({"x": [1, 2, 3, 4, 5]})
        cat = self._make_catalog(df)
        try:
            info = cat.get_table_info("t")
            _, dtype = info.columns[0]
            p = profile_column(cat, "t", "x", dtype)

            assert p.category == "numeric"
            assert p.row_count == 5
            assert p.null_count == 0
            assert p.distinct_count == 5
            assert p.is_unique is True
            assert p.numeric is not None
            assert p.numeric.min_value == 1
            assert p.numeric.max_value == 5
            assert p.numeric.mean == pytest.approx(3.0)
        finally:
            cat.close()

    def test_string_column_with_nulls(self):
        df = pd.DataFrame({"name": ["Alice", "Bob", "Charlie", None, None]})
        cat = self._make_catalog(df)
        try:
            info = cat.get_table_info("t")
            _, dtype = info.columns[0]
            p = profile_column(cat, "t", "name", dtype)

            assert p.category == "string"
            assert p.row_count == 5
            assert p.null_count == 2
            assert p.null_pct == pytest.approx(40.0)
            assert p.distinct_count == 3
            assert p.is_unique is False
            assert p.string is not None
            assert p.string.min_length == 3
            assert p.string.max_length == 7
            assert len(p.sample_values) == 3
        finally:
            cat.close()

    def test_temporal_column(self):
        df = pd.DataFrame({
            "d": pd.to_datetime(["2024-01-01", "2024-06-15", "2024-12-31"]),
        })
        cat = self._make_catalog(df)
        try:
            info = cat.get_table_info("t")
            _, dtype = info.columns[0]
            p = profile_column(cat, "t", "d", dtype)

            assert p.category == "temporal"
            assert p.temporal is not None
            assert "2024-01-01" in p.temporal.min_value
            assert "2024-12-31" in p.temporal.max_value
        finally:
            cat.close()

    def test_unique_detection(self):
        # id is unique and non-null; name is not.
        df = pd.DataFrame({"id": [1, 2, 3], "name": ["a", "a", "b"]})
        cat = self._make_catalog(df)
        try:
            info = cat.get_table_info("t")
            id_profile = profile_column(cat, "t", "id", dict(info.columns)["id"])
            name_profile = profile_column(cat, "t", "name", dict(info.columns)["name"])

            assert id_profile.is_unique is True
            assert name_profile.is_unique is False
        finally:
            cat.close()


# ---------------------------------------------------------------------------
# profile_table
# ---------------------------------------------------------------------------
class TestProfileTable:
    def test_pk_candidates(self):
        df = pd.DataFrame({
            "order_id": [1, 2, 3, 4],
            "customer_id": [10, 10, 20, 20],
            "amount": [100, 100, 200, 200],   # duplicates so it is NOT a PK candidate
        })
        cat = Catalog()
        try:
            cat.register_table("orders", df)
            profile = profile_table(cat, "orders")
            assert profile.pk_candidates == ["order_id"]
        finally:
            cat.close()

    def test_grain_hint_from_id_column(self):
        df = pd.DataFrame({"order_id": [1, 2, 3], "amount": [10, 20, 30]})
        cat = Catalog()
        try:
            cat.register_table("orders", df)
            profile = profile_table(cat, "orders")
            assert profile.grain_hint == "one row per order"
        finally:
            cat.close()

    def test_grain_hint_prefers_id_suffix(self):
        df = pd.DataFrame({
            "customer_id": [1, 2, 3, 4],
            "email": ["a@x", "b@x", "c@x", "d@x"],
            "country": ["US", "CA", "US", "CA"],   # repeats so it is NOT a PK candidate
        })
        cat = Catalog()
        try:
            cat.register_table("customers", df)
            profile = profile_table(cat, "customers")
            assert set(profile.pk_candidates) == {"customer_id", "email"}
            assert profile.grain_hint == "one row per customer"
        finally:
            cat.close()

    def test_grain_hint_none_when_no_unique_column(self):
        df = pd.DataFrame({"a": [1, 1, 2], "b": [10, 20, 20]})
        cat = Catalog()
        try:
            cat.register_table("t", df)
            profile = profile_table(cat, "t")
            assert profile.pk_candidates == []
            assert profile.grain_hint is None
        finally:
            cat.close()

    def test_duplicate_row_count(self):
        df = pd.DataFrame({
            "x": [1, 1, 2, 2, 3],
            "y": ["a", "a", "b", "b", "c"],
        })
        cat = Catalog()
        try:
            cat.register_table("t", df)
            profile = profile_table(cat, "t")
            # 5 rows, 3 distinct → 2 duplicates
            assert profile.duplicate_row_count == 2
        finally:
            cat.close()

    def test_duplicate_count_skippable(self):
        df = pd.DataFrame({"x": [1, 1, 2]})
        cat = Catalog()
        try:
            cat.register_table("t", df)
            profile = profile_table(cat, "t", compute_duplicates=False)
            assert profile.duplicate_row_count == 0
        finally:
            cat.close()


# ---------------------------------------------------------------------------
# profile_all_tables
# ---------------------------------------------------------------------------
class TestProfileAllTables:
    def test_profiles_every_table(self):
        cat = Catalog()
        try:
            cat.register_table("a", pd.DataFrame({"id": [1, 2]}))
            cat.register_table("b", pd.DataFrame({"id": [1, 2, 3]}))
            profiles = profile_all_tables(cat)
            assert set(profiles.keys()) == {"a", "b"}
            assert profiles["a"].row_count == 2
            assert profiles["b"].row_count == 3
        finally:
            cat.close()


# ---------------------------------------------------------------------------
# _derive_grain heuristic (unit, no catalog needed)
# ---------------------------------------------------------------------------
class TestDeriveGrain:
    def test_id_suffix(self):
        assert _derive_grain("orders", ["order_id"]) == "one row per order"

    def test_bare_id_uses_table_name(self):
        assert _derive_grain("products", ["id"]) == "one row per product"

    def test_no_candidates_returns_none(self):
        assert _derive_grain("anything", []) is None

    def test_prefers_id_suffix_over_other_unique(self):
        # email ranks lower than customer_id
        assert _derive_grain(
            "customers", ["email", "customer_id"]
        ) == "one row per customer"