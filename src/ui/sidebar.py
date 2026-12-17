import pandas as pd
import streamlit as st

from src.catalog import Catalog, TableInfo
from src.profiler import ColumnProfile, TableProfile, profile_table


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def render_dataset_panel(catalog: Catalog) -> None:
    """Render the sidebar panel listing all loaded datasets with profiles."""
    st.subheader("Datasets")

    tables: list[TableInfo] = catalog.list_tables()

    if not tables:
        st.caption("No data loaded yet. Upload a CSV or Excel file to begin.")
        return

    st.caption(f"{len(tables)} table(s) loaded")

    for info in tables:
        _render_table_card(catalog, info)

    st.divider()

    if st.button("Clear all datasets", type="secondary", use_container_width=True):
        for info in tables:
            catalog.drop_table(info.name)
            _invalidate_profile_cache(info.name)
        if "loaded_file_keys" in st.session_state:
            st.session_state.loaded_file_keys.clear()
        st.rerun()


# ---------------------------------------------------------------------------
# One table card
# ---------------------------------------------------------------------------
def _render_table_card(catalog: Catalog, info: TableInfo) -> None:
    """Render one expander per table with its full profile."""
    profile = _get_cached_profile(catalog, info.name, info.row_count)

    header = f"{info.name} — {info.row_count:,} rows × {info.column_count} cols"

    with st.expander(header, expanded=False):
        # Grain + source
        if profile.grain_hint:
            st.markdown(f"**Grain:** {profile.grain_hint}")
        if info.source_file:
            st.caption(f"Source: `{info.source_file}`")

        # Duplicate warning
        if profile.duplicate_row_count > 0:
            st.warning(
                f"{profile.duplicate_row_count:,} duplicate row(s) detected."
            )

        # PK candidates
        if profile.pk_candidates:
            keys_str = ", ".join(f"`{k}`" for k in profile.pk_candidates)
            st.caption(f"Primary key candidate(s): {keys_str}")
        else:
            st.caption("No obvious primary key column.")

        # Column profile table
        cols_df = _columns_dataframe(profile)
        st.dataframe(
            cols_df,
            hide_index=True,
            use_container_width=True,
        )

        if st.button(
            "Remove",
            key=f"remove_{info.name}",
            type="secondary",
            use_container_width=True,
        ):
            catalog.drop_table(info.name)
            _invalidate_profile_cache(info.name)
            if "loaded_file_keys" in st.session_state and info.source_file:
                st.session_state.loaded_file_keys = {
                    k for k in st.session_state.loaded_file_keys
                    if k[0] != info.source_file
                }
            st.rerun()


# ---------------------------------------------------------------------------
# Profile caching (per-session, invalidated when row_count changes)
# ---------------------------------------------------------------------------
_PROFILE_CACHE_PREFIX = "profile_cache__"


def _cache_key(table_name: str, row_count: int) -> str:
    return f"{_PROFILE_CACHE_PREFIX}{table_name}__{row_count}"


def _get_cached_profile(
    catalog: Catalog,
    table_name: str,
    row_count: int,
) -> TableProfile:
    key = _cache_key(table_name, row_count)
    if key in st.session_state:
        return st.session_state[key]

    # Compute and cache. Drop any stale entries for this table under different row_counts.
    _invalidate_profile_cache(table_name)
    profile = profile_table(catalog, table_name)
    st.session_state[key] = profile
    return profile


def _invalidate_profile_cache(table_name: str) -> None:
    """Remove any cached profile entries for this table, regardless of row_count."""
    prefix = f"{_PROFILE_CACHE_PREFIX}{table_name}__"
    stale = [k for k in st.session_state.keys() if k.startswith(prefix)]
    for k in stale:
        del st.session_state[k]


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
# Short, scannable type labels. Anything not mapped falls back to the original.
_SHORT_TYPES = {
    "BIGINT": "int",
    "INTEGER": "int",
    "SMALLINT": "int",
    "TINYINT": "int",
    "HUGEINT": "int",
    "DOUBLE": "float",
    "FLOAT": "float",
    "REAL": "float",
    "VARCHAR": "str",
    "TEXT": "str",
    "CHAR": "str",
    "BLOB": "bytes",
    "BOOLEAN": "bool",
    "DATE": "date",
    "TIMESTAMP": "ts",
    "TIMESTAMP_S": "ts",
    "TIMESTAMP_MS": "ts",
    "TIMESTAMP_NS": "ts",
    "TIME": "time",
}


def _short_type(dtype: str) -> str:
    base = dtype.split("(")[0].upper()
    return _SHORT_TYPES.get(base, dtype.lower())


def _format_range(c: ColumnProfile) -> str:
    """Compact summary of a column's value range, varies by category."""
    if c.numeric is not None:
        if c.numeric.min_value is None or c.numeric.max_value is None:
            return ""
        return f"{_fmt_num(c.numeric.min_value)} to {_fmt_num(c.numeric.max_value)}"
    if c.string is not None:
        if c.string.min_length is None:
            return ""
        return f"{c.string.min_length}-{c.string.max_length} chars"
    if c.temporal is not None:
        if not c.temporal.min_value:
            return ""
        return f"{c.temporal.min_value} to {c.temporal.max_value}"
    # 'other' category: show up to 2 sample values
    if c.sample_values:
        return ", ".join(c.sample_values[:2])
    return ""


def _fmt_num(x: float) -> str:
    """Render a number compactly: integers as ints, floats with 2 decimals."""
    if x == int(x):
        return f"{int(x):,}"
    return f"{x:,.2f}"


def _columns_dataframe(profile: TableProfile) -> pd.DataFrame:
    rows = []
    for c in profile.columns:
        name = f"🔑 {c.name}" if c.name in profile.pk_candidates else c.name
        rows.append({
            "column": name,
            "type": _short_type(c.dtype),
            "nulls": f"{c.null_pct:.1f}%" if c.null_count > 0 else "0",
            "distinct": f"{c.distinct_count:,}",
            "range": _format_range(c),
        })
    return pd.DataFrame(rows)