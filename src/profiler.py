from dataclasses import dataclass, field
from typing import Optional
import pandas as pd
from src.catalog import Catalog

# DuckDB type strings we treat as numeric-ish
NUMERIC_TYPES = {
    "TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT",
    "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT",
    "FLOAT", "DOUBLE", "REAL", "DECIMAL",
}

# DuckDB type strings we treat as string-ish
STRING_TYPES = {"VARCHAR", "CHAR", "TEXT", "BLOB"}

# DuckDB type strings we treat as date-ish
TEMPORAL_TYPES = {"DATE", "TIMESTAMP", "TIMESTAMP_S", "TIMESTAMP_MS", "TIMESTAMP_NS", "TIME", "INTERVAL"}


def _category(dtype: str) -> str:
    """Bucket a DuckDB type string into 'numeric' / 'string' / 'temporal' / 'other'."""
    base = dtype.split("(")[0].upper()  # strip DECIMAL(10,2) → DECIMAL
    if base in NUMERIC_TYPES:
        return "numeric"
    if base in STRING_TYPES:
        return "string"
    if base in TEMPORAL_TYPES:
        return "temporal"
    return "other"

@dataclass
class NumericStats:
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    mean: Optional[float] = None
    stddev: Optional[float] = None


@dataclass
class StringStats:
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    avg_length: Optional[float] = None


@dataclass
class TemporalStats:
    min_value: Optional[str] = None  # ISO string for easy JSON / markdown
    max_value: Optional[str] = None


@dataclass
class ColumnProfile:
    name: str
    dtype: str
    category: str                # 'numeric' | 'string' | 'temporal' | 'other'
    row_count: int
    null_count: int
    null_pct: float              # 0.0 to 100.0
    distinct_count: int
    distinct_pct: float          # 0.0 to 100.0; distinct / row_count
    is_unique: bool              # True if distinct_count == row_count and null_count == 0
    sample_values: list[str] = field(default_factory=list)  # up to 5 non-null string reprs
    numeric: Optional[NumericStats] = None
    string: Optional[StringStats] = None
    temporal: Optional[TemporalStats] = None

def profile_column(
    catalog: Catalog,
    table_name: str,
    column_name: str,
    dtype: str,
) -> ColumnProfile:
    """
    Compute a full profile for one column in one or two SQL queries.

    One query grabs the type-agnostic stats (count, null count, distinct count,
    plus type-specific aggregates); a second grabs a few sample values.
    """
    category = _category(dtype)
    col = f'"{column_name}"'
    tbl = f'"{table_name}"'

    # Build the type-specific aggregates on the fly so numeric columns get
    # MIN/MAX/AVG/STDDEV, strings get LENGTH stats, dates get MIN/MAX, and
    # everything else just gets the basic null/distinct counts.
    extras: list[str] = []
    if category == "numeric":
        extras += [
            f"MIN({col}) AS min_val",
            f"MAX({col}) AS max_val",
            f"AVG({col}) AS mean_val",
            f"STDDEV_POP({col}) AS std_val",
        ]
    elif category == "string":
        extras += [
            f"MIN(LENGTH({col})) AS min_len",
            f"MAX(LENGTH({col})) AS max_len",
            f"AVG(LENGTH({col})) AS avg_len",
        ]
    elif category == "temporal":
        extras += [
            f"CAST(MIN({col}) AS VARCHAR) AS min_val",
            f"CAST(MAX({col}) AS VARCHAR) AS max_val",
        ]

    select_parts = [
        "COUNT(*) AS row_count",
        f"COUNT(*) - COUNT({col}) AS null_count",
        f"COUNT(DISTINCT {col}) AS distinct_count",
        *extras,
    ]
    sql = f"SELECT {', '.join(select_parts)} FROM {tbl}"
    agg = catalog.query(sql).iloc[0]

    row_count = int(agg["row_count"])
    null_count = int(agg["null_count"])
    distinct_count = int(agg["distinct_count"])
    null_pct = (null_count / row_count * 100.0) if row_count else 0.0
    distinct_pct = (distinct_count / row_count * 100.0) if row_count else 0.0

    # Sample up to 5 non-null distinct values for quick inspection.
    sample_df = catalog.query(
        f"SELECT DISTINCT {col} AS v FROM {tbl} WHERE {col} IS NOT NULL LIMIT 5"
    )
    sample_values = [str(v) for v in sample_df["v"].tolist()]

    profile = ColumnProfile(
        name=column_name,
        dtype=dtype,
        category=category,
        row_count=row_count,
        null_count=null_count,
        null_pct=null_pct,
        distinct_count=distinct_count,
        distinct_pct=distinct_pct,
        is_unique=(distinct_count == row_count and null_count == 0),
        sample_values=sample_values,
    )

    if category == "numeric":
        profile.numeric = NumericStats(
            min_value=_as_float(agg.get("min_val")),
            max_value=_as_float(agg.get("max_val")),
            mean=_as_float(agg.get("mean_val")),
            stddev=_as_float(agg.get("std_val")),
        )
    elif category == "string":
        profile.string = StringStats(
            min_length=_as_int(agg.get("min_len")),
            max_length=_as_int(agg.get("max_len")),
            avg_length=_as_float(agg.get("avg_len")),
        )
    elif category == "temporal":
        profile.temporal = TemporalStats(
            min_value=agg.get("min_val"),
            max_value=agg.get("max_val"),
        )

    return profile

# ---------- small cast helpers (tolerate NaN and None cleanly) ----------
def _as_float(v) -> Optional[float]:
    if v is None or pd.isna(v):
        return None
    return float(v)


def _as_int(v) -> Optional[int]:
    if v is None or pd.isna(v):
        return None
    return int(v)

@dataclass
class TableProfile:
    table_name: str
    source_file: Optional[str]
    row_count: int
    column_count: int
    duplicate_row_count: int
    pk_candidates: list[str]           # column names that are unique and non-null
    grain_hint: Optional[str]          # e.g. "one row per order"
    columns: list[ColumnProfile] = field(default_factory=list)

# Common ID-like suffixes and names we use to guess what a row represents.
_ID_SUFFIXES = ("_id", "_key", "_no", "_number", "_uuid")


def _derive_grain(table_name: str, pk_candidates: list[str]) -> Optional[str]:
    """
    Heuristic: pick the strongest PK candidate and turn its name into a
    human-readable 'one row per ...' description.

    Examples:
        pk='order_id'    -> "one row per order"
        pk='customer_id' -> "one row per customer"
        pk='id' on table 'products' -> "one row per product"
        no PK candidates -> None
    """
    if not pk_candidates:
        return None

    # Prefer an ID-looking column if one exists.
    def rank(name: str) -> int:
        lower = name.lower()
        if lower == "id":
            return 1
        for suffix in _ID_SUFFIXES:
            if lower.endswith(suffix):
                return 0
        return 2

    best = sorted(pk_candidates, key=rank)[0]
    noun = best.lower()

    if noun == "id":
        # Bare 'id' column has no inherent noun; fall back to the table name.
        noun = ""
    else:
        # Strip common ID suffixes to get the noun.
        for suffix in _ID_SUFFIXES:
            if noun.endswith(suffix):
                noun = noun[: -len(suffix)]
                break

    # If the stripped name is empty (col was just 'id'), fall back to table name.
    if not noun:
        noun = table_name.rstrip("s") or table_name  # crude singular

    return f"one row per {noun}".replace("_", " ")

def profile_table(
    catalog: Catalog,
    table_name: str,
    compute_duplicates: bool = True,
) -> TableProfile:
    """
    Profile one table end to end: every column + table-level stats.

    Set compute_duplicates=False on very wide tables where a full SELECT DISTINCT
    would be expensive. For narrow or small tables it is fine.
    """
    info = catalog.get_table_info(table_name)

    # Per-column profiles
    columns: list[ColumnProfile] = []
    for col_name, col_type in info.columns:
        columns.append(profile_column(catalog, table_name, col_name, col_type))

    # Primary key candidates are columns that are unique AND non-null.
    pk_candidates = [c.name for c in columns if c.is_unique]

    # Duplicate rows: total rows minus distinct rows (one extra query).
    duplicate_row_count = 0
    if compute_duplicates and info.row_count > 0:
        distinct_df = catalog.query(
            f'SELECT COUNT(*) AS n FROM (SELECT DISTINCT * FROM "{table_name}")'
        )
        distinct_count = int(distinct_df["n"].iloc[0])
        duplicate_row_count = max(info.row_count - distinct_count, 0)

    return TableProfile(
        table_name=table_name,
        source_file=info.source_file,
        row_count=info.row_count,
        column_count=info.column_count,
        duplicate_row_count=duplicate_row_count,
        pk_candidates=pk_candidates,
        grain_hint=_derive_grain(table_name, pk_candidates),
        columns=columns,
    )

def profile_all_tables(
    catalog: Catalog,
    compute_duplicates: bool = True,
) -> dict[str, TableProfile]:
    """Profile every table currently in the catalog. Returns {table_name: TableProfile}."""
    profiles: dict[str, TableProfile] = {}
    for info in catalog.list_tables():
        profiles[info.name] = profile_table(
            catalog,
            info.name,
            compute_duplicates=compute_duplicates,
        )
    return profiles