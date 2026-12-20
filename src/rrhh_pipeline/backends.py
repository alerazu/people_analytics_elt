"""Destinos del pipeline: DuckDB (local, sin cuenta) y BigQuery.

Los dos exponen la misma interfaz, así el resto del código no sabe dónde corre.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from rrhh_pipeline import LAYERS


class Backend(Protocol):
    dialect: str

    def setup(self) -> None: ...
    def table_ref(self, layer: str, name: str) -> str: ...
    def execute(self, sql: str) -> None: ...
    def query(self, sql: str) -> list[tuple]: ...
    def load_raw(self, table: str, columns: list[str], rows: list[list[str]]) -> None: ...
    def append_rows(
        self, layer: str, table: str, schema: list[tuple[str, str]], rows: list[list]
    ) -> None: ...


class DuckDBBackend:
    """Cada capa es un schema dentro de un archivo .duckdb (o en memoria)."""

    dialect = "duckdb"
    _types = {"STRING": "VARCHAR", "INT64": "BIGINT"}

    def __init__(self, path: str | Path = ":memory:"):
        import duckdb

        self.con = duckdb.connect(str(path))

    def setup(self) -> None:
        for layer in LAYERS:
            self.con.execute(f"CREATE SCHEMA IF NOT EXISTS {layer}")

    def table_ref(self, layer: str, name: str) -> str:
        return f"{layer}.{name}"

    def execute(self, sql: str) -> None:
        self.con.execute(sql)

    def query(self, sql: str) -> list[tuple]:
        return self.con.execute(sql).fetchall()

    def load_raw(self, table: str, columns: list[str], rows: list[list[str]]) -> None:
        cols = ", ".join(f"{c} VARCHAR" for c in columns)
        self.con.execute(f"CREATE OR REPLACE TABLE raw.{table} ({cols})")
        marks = ", ".join("?" for _ in columns)
        self.con.executemany(f"INSERT INTO raw.{table} VALUES ({marks})", rows)

    def append_rows(self, layer, table, schema, rows) -> None:
        cols = ", ".join(f"{c} {self._types[t]}" for c, t in schema)
        self.con.execute(f"CREATE TABLE IF NOT EXISTS {layer}.{table} ({cols})")
        marks = ", ".join("?" for _ in schema)
        self.con.executemany(f"INSERT INTO {layer}.{table} VALUES ({marks})", rows)


class BigQueryBackend:
    """Cada capa es un dataset: rrhh_raw, rrhh_staging, rrhh_marts y rrhh_ops.

    Usa solo jobs de carga y CREATE TABLE AS SELECT, así funciona en el sandbox
    gratuito de BigQuery, que no permite INSERT ni streaming.
    """

    dialect = "bigquery"

    def __init__(self, project: str, location: str = "US", prefix: str = "rrhh"):
        from google.cloud import bigquery

        self.bq = bigquery
        self.project, self.location, self.prefix = project, location, prefix
        self.client = bigquery.Client(project=project, location=location)

    def _table_id(self, layer: str, name: str) -> str:
        return f"{self.project}.{self.prefix}_{layer}.{name}"

    def setup(self) -> None:
        for layer in LAYERS:
            dataset = self.bq.Dataset(f"{self.project}.{self.prefix}_{layer}")
            dataset.location = self.location
            self.client.create_dataset(dataset, exists_ok=True)

    def table_ref(self, layer: str, name: str) -> str:
        return f"`{self._table_id(layer, name)}`"

    def execute(self, sql: str) -> None:
        self.client.query(sql).result()

    def query(self, sql: str) -> list[tuple]:
        return [tuple(row.values()) for row in self.client.query(sql).result()]

    def _load(self, table_id, schema, rows, disposition) -> None:
        config = self.bq.LoadJobConfig(
            schema=[self.bq.SchemaField(c, t) for c, t in schema],
            write_disposition=disposition,
        )
        names = [c for c, _ in schema]
        payload = [dict(zip(names, r, strict=True)) for r in rows]
        self.client.load_table_from_json(payload, table_id, job_config=config).result()

    def load_raw(self, table: str, columns: list[str], rows: list[list[str]]) -> None:
        schema = [(c, "STRING") for c in columns]
        self._load(self._table_id("raw", table), schema, rows, "WRITE_TRUNCATE")

    def append_rows(self, layer, table, schema, rows) -> None:
        self._load(self._table_id(layer, table), schema, rows, "WRITE_APPEND")
