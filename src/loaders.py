import re
from io import BytesIO
from pathlib import Path
from typing import Union, IO
import pandas as pd


# File-like objects from Streamlit, open(), or BytesIO
FileLike = Union[BytesIO, "IO"]


def sanitize_table_name(name: str) -> str:
    """
    Turn a filename or sheet name into a safe DuckDB identifier.

    Examples:
        'Q4 Sales Report (final).csv' -> 'q4_sales_report_final'
        '2024 metrics'                -> '_2024_metrics'
        ''                            -> 'unnamed'
    """
    # Drop the extension if present
    stem = Path(name).stem if name else ""

    # Lowercase, replace any non-alphanumeric char with underscore
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", stem.lower())

    # Strip leading/trailing underscores
    cleaned = cleaned.strip("_")

    # SQL identifiers cannot start with a digit; prefix if needed
    if cleaned and cleaned[0].isdigit():
        cleaned = "_" + cleaned

    # Guard against empty result
    if not cleaned:
        cleaned = "unnamed"

    return cleaned

# CSV file loader
def load_csv(file: FileLike) -> pd.DataFrame:
    """Load a CSV file-like object into a DataFrame."""
    # Streamlit uploaded files may have been read before; reset position.
    if hasattr(file, "seek"):
        file.seek(0)

    try:
        df = pd.read_csv(file)
    except UnicodeDecodeError:
        # fallback to latin-1 encoding if utf-8 fails
        if hasattr(file, "seek"):
            file.seek(0)
        df = pd.read_csv(file, encoding="latin-1")

    if df.empty:
        raise ValueError("CSV file is empty or contains no rows")

    return df

# Excel file loader
def load_excel(file: FileLike) -> list[tuple[str, pd.DataFrame]]:
    """
    Load every sheet of an Excel file as a list of (sheet_name, DataFrame).

    Empty sheets are skipped.
    """
    if hasattr(file, "seek"):
        file.seek(0)

    # sheet_name=None returns a dict of {sheet_name: DataFrame}
    sheets: dict[str, pd.DataFrame] = pd.read_excel(file, sheet_name=None)

    result: list[tuple[str, pd.DataFrame]] = []
    for raw_name, df in sheets.items():
        if df.empty:
            continue
        clean_name = sanitize_table_name(raw_name)
        result.append((clean_name, df))

    if not result:
        raise ValueError("Excel file has no non-empty sheets")

    return result


# dispatch table for file loaders
def load_file(uploaded_file) -> list[tuple[str, pd.DataFrame]]:
    """
    Load any supported file into a list of (table_name, DataFrame).

    - CSV → list of 1 tuple using the filename as the table name.
    - Excel → list of 1+ tuples, one per non-empty sheet, sheet-named.
    """
    filename = getattr(uploaded_file, "name", None) or str(uploaded_file)
    ext = Path(filename).suffix.lower()
    base_name = sanitize_table_name(filename)

    if ext == ".csv":
        df = load_csv(uploaded_file)
        return [(base_name, df)]

    if ext in (".xlsx", ".xls"):
        sheets = load_excel(uploaded_file)
        # Prefix sheet-based names with the file's base name
        # so sales.xlsx::Q1 becomes sales_q1 (prevents cross-file name collisions)
        if len(sheets) == 1:
            # Single sheet: just use the file base name
            return [(base_name, sheets[0][1])]
        return [(f"{base_name}_{sheet_name}", df) for sheet_name, df in sheets]

    raise ValueError(f"Unsupported file type: {ext}")