import streamlit as st
from pathlib import Path

import pandas as pd

from src.catalog import Catalog
from src.loaders import load_file
from src.ui.sidebar import render_dataset_panel
from src.profiler import TableProfile, profile_table
from src.data_dictionary import generate_dictionary

def _get_all_profiles(catalog: Catalog) -> dict[str, TableProfile]:
    """
    Fetch a profile for every table, reusing the sidebar cache when available.
    Any missing profiles are computed and cached under the same key format
    the sidebar uses, so both views stay in sync.
    """
    profiles: dict[str, TableProfile] = {}
    for info in catalog.list_tables():
        cache_key = f"profile_cache__{info.name}__{info.row_count}"
        if cache_key in st.session_state:
            profiles[info.name] = st.session_state[cache_key]
        else:
            profile = profile_table(catalog, info.name)
            st.session_state[cache_key] = profile
            profiles[info.name] = profile
    return profiles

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
# Main area: tabs for Overview and Data Dictionary
# -------------------------------------------------------------------
st.divider()
tables = catalog.list_tables()

tab_overview, tab_dict = st.tabs(["Overview", "Data Dictionary"])

with tab_overview:
    if not tables:
        st.info("No data loaded yet. Upload a CSV or Excel file to begin.")
    else:
        total_rows = sum(t.row_count for t in tables)
        st.success(
            f"Loaded **{len(tables)}** table(s), "
            f"**{total_rows:,}** total rows. See the sidebar for details."
        )

with tab_dict:
    if not tables:
        st.info(
            "The data dictionary will appear here once you load a dataset. "
            "It is also what the agent will read when it plans an analysis."
        )
    else:
        profiles = _get_all_profiles(catalog)
        md = generate_dictionary(profiles)

        st.caption(
            "Auto-generated from the loaded datasets. "
            "This is the same context the agent will read at planning time."
        )

        st.download_button(
            "Download dictionary.md",
            data=md,
            file_name="dictionary.md",
            mime="text/markdown",
        )

        st.markdown(md)