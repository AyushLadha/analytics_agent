import streamlit as st

from src.catalog import Catalog
from src.loaders import load_file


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

# Small debug control; remove later or move into a settings expander.
if st.button("Reset session"):
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.rerun()
    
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
                st.toast(
                    f"Loaded {table_name} ({len(df):,} rows)",
                    icon="✅",
                )
            except Exception as exc:
                st.error(f"Could not register table **{table_name}**: {exc}")

        st.session_state.loaded_file_keys.add(key)


# -------------------------------------------------------------------
# Main area: status of what has been loaded
# -------------------------------------------------------------------
st.divider()

tables = catalog.list_tables()

if not tables:
    st.info("No data loaded yet. Upload a CSV or Excel file to begin.")
else:
    st.success(f"Loaded **{len(tables)}** table(s).")
    for info in tables:
        st.write(
            f"- **{info.name}** — {info.row_count:,} rows, "
            f"{info.column_count} columns"
            + (f" (from `{info.source_file}`)" if info.source_file else "")
        )