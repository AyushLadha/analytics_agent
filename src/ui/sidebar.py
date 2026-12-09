import pandas as pd
import streamlit as st

from src.catalog import Catalog, TableInfo


def render_dataset_panel(catalog: Catalog) -> None:
    """Render the sidebar panel listing all loaded datasets."""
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
        # Also drop the per-session upload memory so the files can be re-added
        if "loaded_file_keys" in st.session_state:
            st.session_state.loaded_file_keys.clear()
        st.rerun()


def _render_table_card(catalog: Catalog, info: TableInfo) -> None:
    """Render one expander per table with details and a remove button."""
    header = f"{info.name} — {info.row_count:,} rows × {info.column_count} cols"

    with st.expander(header, expanded=False):
        if info.source_file:
            st.caption(f"Source: `{info.source_file}`")

        # Columns table (name + dtype)
        cols_df = pd.DataFrame(info.columns, columns=["column", "dtype"])
        st.dataframe(
            cols_df,
            hide_index=True,
            use_container_width=True,
        )

        # Unique key per button prevents Streamlit from merging buttons
        # across tables (two buttons with the same label would collide).
        if st.button(
            "Remove",
            key=f"remove_{info.name}",
            type="secondary",
            use_container_width=True,
        ):
            catalog.drop_table(info.name)
            # Also forget any upload-key tied to this source so re-upload works
            if "loaded_file_keys" in st.session_state and info.source_file:
                st.session_state.loaded_file_keys = {
                    k for k in st.session_state.loaded_file_keys
                    if k[0] != info.source_file
                }
            st.rerun()