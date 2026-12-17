import streamlit as st
from pathlib import Path
import pandas as pd
from src.catalog import Catalog
from src.loaders import load_file
from src.ui.sidebar import render_dataset_panel

# -------------------------------------------------------------------
# Page setup
# -------------------------------------------------------------------
st.set_page_config(
    page_title="Analyst Agent",
    page_icon="📊",
    layout="wide",
)

st.title("Analyst Agent")
st.caption(
    "Upload one or more datasets. Ask business questions in plain English. "
    "Get analysis, charts, and a shareable report."
)

# -------------------------------------------------------------------
# Session state: one Catalog for the whole session
# -------------------------------------------------------------------
if "catalog" not in st.session_state:
    st.session_state.catalog = Catalog()

if "loaded_file_keys" not in st.session_state:
    # Tracks which uploaded files have already been ingested this session.
    # Streamlit re-delivers every uploaded file on every rerun, so we
    # dedupe by (name, size) to avoid re-registering the same file.
    st.session_state.loaded_file_keys = set()

catalog: Catalog = st.session_state.catalog
    
# -------------------------------------------------------------------
# File uploader
# -------------------------------------------------------------------
uploaded_files = st.file_uploader(
    "Upload CSV or Excel files",
    type=["csv", "xlsx", "xls"],
    accept_multiple_files=True,
    help="You can upload multiple files at once. Excel files with multiple sheets will become one table per sheet.",
)

if uploaded_files:
    for uploaded in uploaded_files:
        key = (uploaded.name, uploaded.size)
        if key in st.session_state.loaded_file_keys:
            continue  # already ingested earlier in this session

        try:
            tables = load_file(uploaded)
        except Exception as exc:
            st.error(f"Could not load **{uploaded.name}**: {exc}")
            continue

        for table_name, df in tables:
            try:
                catalog.register_table(
                    name=table_name,
                    df=df,
                    source_file=uploaded.name,
                )
                 # Drop any stale profile cached under this table name.
                for k in [k for k in st.session_state.keys()
                    if k.startswith(f"profile_cache__{table_name}__")]:
                    del st.session_state[k]
                st.toast(
                    f"Loaded {table_name} ({len(df):,} rows)",
                    icon="✅",
                )
            except Exception as exc:
                st.error(f"Could not register table **{table_name}**: {exc}")

        st.session_state.loaded_file_keys.add(key)

# -------------------------------------------------------------------
# Sample data loader (for demos)
# -------------------------------------------------------------------

SAMPLE_DIR = Path(__file__).resolve().parent / "data" / "samples"

if SAMPLE_DIR.exists() and any(SAMPLE_DIR.glob("*.csv")):
    if st.button("📦 Load sample datasets"):
        loaded_any = False
        for csv_path in sorted(SAMPLE_DIR.glob("*.csv")):
            table_name = csv_path.stem  # 'customers', 'products', 'sales'
            try:
                df = pd.read_csv(csv_path)
                catalog.register_table(
                    name=table_name,
                    df=df,
                    source_file=csv_path.name,
                )
                # Drop any stale profile cached under this table name.
                for k in [
                    k for k in st.session_state.keys()
                    if k.startswith(f"profile_cache__{table_name}__")
                ]:
                    del st.session_state[k]

                st.toast(
                    f"Loaded sample {table_name} ({len(df):,} rows)",
                    icon="✅",
                )
                loaded_any = True
            except Exception as exc:
                st.error(f"Could not load sample **{csv_path.name}**: {exc}")

        if loaded_any:
            st.rerun()
            
# -------------------------------------------------------------------
# Sidebar: dataset panel + debug tools
# -------------------------------------------------------------------
with st.sidebar:
    render_dataset_panel(catalog)
    st.divider()
    with st.expander("Debug"):
        if st.button("Reset session"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()

# -------------------------------------------------------------------
# Main area: status of what has been loaded
# -------------------------------------------------------------------

st.divider()
tables = catalog.list_tables()

if not tables:
    st.info("No data loaded yet. Upload a CSV or Excel file to begin.")
else:
    total_rows = sum(t.row_count for t in tables)
    st.success(
        f"Loaded **{len(tables)}** table(s), "
        f"**{total_rows:,}** total rows. See the sidebar for details."
    )