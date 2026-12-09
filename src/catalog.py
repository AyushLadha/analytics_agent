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

    Each operation runs on its own cursor and is explicitly closed,
    so one failed or interrupted call cannot leave the connection busy.
    """

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.conn = duckdb.connect(db_path or ":memory:")
        self._source_files: dict[str, str] = {}

    # ---------- internal helpers ----------
    def _run_df(self, sql: str, params: Optional[list] = None) -> pd.DataFrame:
        """Run SQL on a fresh cursor and return the full result as a DataFrame."""
        cur = self.conn.cursor()
        try:
            if params is None:
                cur.execute(sql)
            else:
                cur.execute(sql, params)
            return cur.fetchdf()
        finally:
            cur.close()

    def _run_all(self, sql: str, params: Optional[list] = None) -> list[tuple]:
        """Run SQL on a fresh cursor and return all rows as tuples."""
        cur = self.conn.cursor()
        try:
            if params is None:
                cur.execute(sql)
            else:
                cur.execute(sql, params)
            return cur.fetchall()
        finally:
            cur.close()

    def _run_void(self, sql: str, params: Optional[list] = None) -> None:
        """Run SQL that has no result we care about (DDL, DROP, etc.)."""
        cur = self.conn.cursor()
        try:
            if params is None:
                cur.execute(sql)
            else:
                cur.execute(sql, params)
            cur.fetchall()  # consume any rows DuckDB returns (e.g. row counts)
        finally:
            cur.close()

    # ---------- public API ----------
    def register_table(
        self,
        name: str,
        df: pd.DataFrame,
        source_file: Optional[str] = None,
    ) -> None:
        if df is None or df.empty:
            raise ValueError(f"Cannot register empty DataFrame as table '{name}'")

        # Make df visible to DuckDB's replacement scan on this cursor.
        self._run_void(f'DROP TABLE IF EXISTS "{name}"')
        cur = self.conn.cursor()
        try:
            cur.register("_tmp_register_view", df)
            try:
                cur.execute(
                    f'CREATE TABLE "{name}" AS SELECT * FROM _tmp_register_view'
                ).fetchall()
            finally:
                cur.unregister("_tmp_register_view")
        finally:
            cur.close()

        if source_file is not None:
            self._source_files[name] = source_file

    def _table_exists(self, name: str) -> bool:
        rows = self._run_all(
            "SELECT 1 FROM information_schema.tables WHERE table_name = ?",
            [name],
        )
        return len(rows) > 0

    def get_table_info(self, name: str) -> TableInfo:
        if not self._table_exists(name):
            raise KeyError(f"Table '{name}' not found in catalog")

        schema_df = self._run_df(f'DESCRIBE "{name}"')
        columns: list[tuple[str, str]] = list(
            zip(schema_df["column_name"], schema_df["column_type"])
        )

        count_rows = self._run_all(f'SELECT COUNT(*) FROM "{name}"')
        row_count = int(count_rows[0][0])

        return TableInfo(
            name=name,
            source_file=self._source_files.get(name),
            row_count=row_count,
            column_count=len(columns),
            columns=columns,
        )

    def list_tables(self) -> list[TableInfo]:
        tables_df = self._run_df("SHOW TABLES")
        names = sorted(tables_df["name"].tolist()) if not tables_df.empty else []
        return [self.get_table_info(n) for n in names]

    def drop_table(self, name: str) -> None:
        self._run_void(f'DROP TABLE IF EXISTS "{name}"')
        self._source_files.pop(name, None)

    def query(self, sql: str) -> pd.DataFrame:
        return self._run_df(sql)

    def close(self) -> None:
        self.conn.close()