"""Smoke tests for the core data plumbing.

These are deliberately cheap and deterministic. They catch regressions
in the sanitizer, loaders, and Catalog without any Streamlit or disk I/O
concerns. Run with: pytest
"""
from io import BytesIO

import pandas as pd
import pytest

from src.catalog import Catalog
from src.loaders import load_csv, load_file, sanitize_table_name


# ---------------------------------------------------------------------------
# sanitize_table_name
# ---------------------------------------------------------------------------
class TestSanitizeTableName:
    def test_basic_filename(self):
        assert sanitize_table_name("Sales Data.csv") == "sales_data"

    def test_parentheses_and_spaces(self):
        assert sanitize_table_name("Q4 Sales Report (final).csv") == "q4_sales_report_final"

    def test_leading_digit_gets_prefix(self):
        assert sanitize_table_name("2024 metrics") == "_2024_metrics"

    def test_empty_becomes_unnamed(self):
        assert sanitize_table_name("") == "unnamed"

    def test_only_special_chars_becomes_unnamed(self):
        assert sanitize_table_name("---!@#---") == "unnamed"

    def test_no_double_underscores(self):
        result = sanitize_table_name("A   B   C")
        assert "__" not in result
        assert result == "a_b_c"


# ---------------------------------------------------------------------------
# load_csv / load_file
# ---------------------------------------------------------------------------
class TestLoaders:
    def test_load_csv_basic(self):
        buf = BytesIO(b"id,name\n1,alice\n2,bob\n3,carol\n")
        df = load_csv(buf)
        assert len(df) == 3
        assert list(df.columns) == ["id", "name"]

    def test_load_csv_empty_raises(self):
        buf = BytesIO(b"")
        with pytest.raises(Exception):  # pandas raises EmptyDataError
            load_csv(buf)

    def test_load_file_csv_dispatcher(self):
        buf = BytesIO(b"id,value\n10,100\n20,200\n")
        buf.name = "My Metrics.csv"
        result = load_file(buf)
        assert len(result) == 1
        table_name, df = result[0]
        assert table_name == "my_metrics"
        assert len(df) == 2

    def test_load_file_unknown_extension_raises(self):
        buf = BytesIO(b"something")
        buf.name = "data.unknown"
        with pytest.raises(ValueError):
            load_file(buf)


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------
class TestCatalog:
    def test_register_and_list(self):
        cat = Catalog()
        try:
            df = pd.DataFrame({"id": [1, 2, 3], "name": ["a", "b", "c"]})
            cat.register_table("demo", df, source_file="demo.csv")

            tables = cat.list_tables()
            assert len(tables) == 1

            info = tables[0]
            assert info.name == "demo"
            assert info.row_count == 3
            assert info.column_count == 2
            assert info.source_file == "demo.csv"
        finally:
            cat.close()

    def test_register_multiple_tables(self):
        cat = Catalog()
        try:
            cat.register_table("first", pd.DataFrame({"x": [1, 2]}))
            cat.register_table("second", pd.DataFrame({"y": [10]}))
            cat.register_table("third", pd.DataFrame({"z": [100, 200, 300]}))

            tables = cat.list_tables()
            assert {t.name for t in tables} == {"first", "second", "third"}
        finally:
            cat.close()

    def test_register_replaces_existing(self):
        cat = Catalog()
        try:
            cat.register_table("t", pd.DataFrame({"x": [1, 2, 3]}))
            assert cat.get_table_info("t").row_count == 3

            cat.register_table("t", pd.DataFrame({"x": [10, 20]}))
            assert cat.get_table_info("t").row_count == 2
        finally:
            cat.close()

    def test_drop_table(self):
        cat = Catalog()
        try:
            cat.register_table("todrop", pd.DataFrame({"x": [1]}))
            assert len(cat.list_tables()) == 1

            cat.drop_table("todrop")
            assert len(cat.list_tables()) == 0
        finally:
            cat.close()

    def test_drop_nonexistent_is_noop(self):
        cat = Catalog()
        try:
            cat.drop_table("never_existed")  # should not raise
            assert len(cat.list_tables()) == 0
        finally:
            cat.close()

    def test_empty_dataframe_rejected(self):
        cat = Catalog()
        try:
            with pytest.raises(ValueError):
                cat.register_table("empty", pd.DataFrame())
        finally:
            cat.close()

    def test_query_returns_dataframe(self):
        cat = Catalog()
        try:
            cat.register_table("nums", pd.DataFrame({"n": [1, 2, 3, 4, 5]}))
            result = cat.query("SELECT SUM(n) AS total FROM nums")
            assert result["total"].iloc[0] == 15
        finally:
            cat.close()