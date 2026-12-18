"""Generate a markdown data dictionary from table profiles.

The output is readable by humans and, more importantly, becomes the
context payload the agent will read at planning time (Weeks 3-4).
"""
from pathlib import Path

from src.profiler import ColumnProfile, TableProfile


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def generate_dictionary(profiles: dict[str, TableProfile]) -> str:
    """Build the full markdown dictionary from a {table_name: TableProfile} dict."""
    if not profiles:
        return "# Data Dictionary\n\n_No tables loaded._\n"

    sections: list[str] = [
        "# Data Dictionary",
        "",
        _render_summary(profiles),
        _render_overview_table(profiles),
        "---",
    ]
    for name in sorted(profiles.keys()):
        sections.append(_render_table_section(profiles[name]))
        sections.append("---")

    # Strip trailing divider
    if sections[-1] == "---":
        sections.pop()

    return "\n\n".join(sections).strip() + "\n"


def write_dictionary(profiles: dict[str, TableProfile], path: Path) -> None:
    """Write the dictionary to disk. Creates the parent folder if needed."""
    content = generate_dictionary(profiles)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# Section renderers
# ---------------------------------------------------------------------------
def _render_summary(profiles: dict[str, TableProfile]) -> str:
    total_rows = sum(p.row_count for p in profiles.values())
    return f"_Auto-generated. {len(profiles)} table(s), {total_rows:,} total rows._"


def _render_overview_table(profiles: dict[str, TableProfile]) -> str:
    lines = [
        "## Overview",
        "",
        "| Table | Rows | Columns | Grain | PK Candidates |",
        "|-------|-----:|--------:|-------|---------------|",
    ]
    for name in sorted(profiles.keys()):
        p = profiles[name]
        grain = p.grain_hint or "_unknown_"
        pks = (
            ", ".join(f"`{k}`" for k in p.pk_candidates)
            if p.pk_candidates else "_none_"
        )
        lines.append(
            f"| `{p.table_name}` | {p.row_count:,} | {p.column_count} | {grain} | {pks} |"
        )
    return "\n".join(lines)


def _render_table_section(p: TableProfile) -> str:
    lines: list[str] = [f"## {p.table_name}", ""]

    meta: list[str] = []
    if p.grain_hint:
        meta.append(f"**Grain:** {p.grain_hint}")
    meta.append(f"**Rows:** {p.row_count:,}")
    meta.append(f"**Columns:** {p.column_count}")
    if p.source_file:
        meta.append(f"**Source:** `{p.source_file}`")
    if p.pk_candidates:
        pks = ", ".join(f"`{k}`" for k in p.pk_candidates)
        meta.append(f"**Primary key candidates:** {pks}")
    if p.duplicate_row_count > 0:
        meta.append(f"**Duplicate rows:** {p.duplicate_row_count:,}")

    # Two trailing spaces + newline = markdown hard break (so each meta line stacks).
    lines.append("  \n".join(meta))
    lines.append("")

    lines.append("### Columns")
    lines.append("")
    lines.append("| Column | Type | Nulls | Distinct | Range / Samples |")
    lines.append("|--------|------|------:|---------:|-----------------|")
    for col in p.columns:
        lines.append(_render_column_row(col, p.pk_candidates))

    return "\n".join(lines)


def _render_column_row(c: ColumnProfile, pk_names: list[str]) -> str:
    name = f"🔑 {c.name}" if c.name in pk_names else c.name
    dtype = _short_type(c.dtype)
    nulls = f"{c.null_pct:.1f}%" if c.null_count > 0 else "0"
    distinct = f"{c.distinct_count:,}"
    rng = _range_or_samples(c)
    return f"| {name} | {dtype} | {nulls} | {distinct} | {rng} |"


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
_SHORT_TYPES = {
    "BIGINT": "int", "INTEGER": "int", "SMALLINT": "int",
    "TINYINT": "int", "HUGEINT": "int",
    "DOUBLE": "float", "FLOAT": "float", "REAL": "float",
    "VARCHAR": "str", "TEXT": "str", "CHAR": "str",
    "BOOLEAN": "bool",
    "DATE": "date", "TIMESTAMP": "ts", "TIMESTAMP_S": "ts",
    "TIMESTAMP_MS": "ts", "TIMESTAMP_NS": "ts", "TIME": "time",
}


def _short_type(dtype: str) -> str:
    base = dtype.split("(")[0].upper()
    return _SHORT_TYPES.get(base, dtype.lower())


def _range_or_samples(c: ColumnProfile) -> str:
    """Compact per-column summary: enumerate values if few, else show a range."""
    # Low-cardinality: list every distinct value (great for categorical columns).
    if 0 < c.distinct_count <= 10 and c.sample_values:
        return ", ".join(c.sample_values[: c.distinct_count])

    if c.numeric is not None and c.numeric.min_value is not None:
        return f"{_fmt_num(c.numeric.min_value)} to {_fmt_num(c.numeric.max_value)}"

    if c.string is not None and c.string.min_length is not None:
        parts = [f"{c.string.min_length}-{c.string.max_length} chars"]
        if c.sample_values:
            parts.append(f"e.g. {c.sample_values[0]}")
        return "; ".join(parts)

    if c.temporal is not None and c.temporal.min_value:
        return f"{c.temporal.min_value} to {c.temporal.max_value}"

    if c.sample_values:
        return ", ".join(c.sample_values[:3])
    return ""


def _fmt_num(x: float) -> str:
    if x == int(x):
        return f"{int(x):,}"
    return f"{x:,.2f}"