from dataclasses import dataclass
from typing import Optional

import duckdb
import pandas as pd


@dataclass
class TableInfo:
    """Lightweight metadata for one table in the catalog."""
    name: str
    source_file: Optional[str]
    row_count: int
    column_count: int
    columns: list[tuple[str, str]]


class Catalog:
    """
    Session-scoped registry of DuckDB tables.

    Owns a single DuckDB connection and parallel metadata (source filenames)
    that DuckDB itself does not persist.
    """

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.conn = duckdb.connect(db_path or ":memory:")
        self._source_files: dict[str, str] = {}

    def register_table(
        self,
        name: str,
        df: pd.DataFrame,
        source_file: Optional[str] = None,
    ) -> None:
        if df is None or df.empty:
            raise ValueError(f"Cannot register empty DataFrame as table '{name}'")

        self.conn.register("_tmp_register_view", df)
        self.conn.execute(
            f'CREATE OR REPLACE TABLE "{name}" AS SELECT * FROM _tmp_register_view'
        )
        self.conn.unregister("_tmp_register_view")

        if source_file is not None:
            self._source_files[name] = source_file

    def _table_exists(self, name: str) -> bool:
        result = self.conn.execute(
            "SELECT 1 FROM information_schema.tables WHERE table_name = ?",
            [name],
        ).fetchone()
        return result is not None

    def get_table_info(self, name: str) -> TableInfo:
        if not self._table_exists(name):
            raise KeyError(f"Table '{name}' not found in catalog")

        schema_df = self.conn.execute(f'DESCRIBE "{name}"').fetchdf()
        columns: list[tuple[str, str]] = list(
            zip(schema_df["column_name"], schema_df["column_type"])
        )

        row_count: int = self.conn.execute(
            f'SELECT COUNT(*) FROM "{name}"'
        ).fetchone()[0]

        return TableInfo(
            name=name,
            source_file=self._source_files.get(name),
            row_count=row_count,
            column_count=len(columns),
            columns=columns,
        )

    def list_tables(self) -> list[TableInfo]:
        tables_df = self.conn.execute("SHOW TABLES").fetchdf()
        names = sorted(tables_df["name"].tolist()) if not tables_df.empty else []
        return [self.get_table_info(n) for n in names]

    def drop_table(self, name: str) -> None:
        self.conn.execute(f'DROP TABLE IF EXISTS "{name}"')
        self._source_files.pop(name, None)

    def query(self, sql: str) -> pd.DataFrame:
        return self.conn.execute(sql).fetchdf()

    def close(self) -> None:
        self.conn.close()