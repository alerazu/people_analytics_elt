"""Valida que el SQL compilado para BigQuery sea sintácticamente correcto.

No necesita cuenta de Google Cloud: compila cada modelo con el dialecto de
BigQuery y lo parsea con sqlglot. Así un error de sintaxis se detecta en CI,
antes de llegar a BigQuery.
"""

from pathlib import Path

import pytest

from rrhh_pipeline.quality import CHECKS, check_sql
from rrhh_pipeline.transform import compile_model, discover, make_resolvers, render

sqlglot = pytest.importorskip("sqlglot")
SQL_DIR = Path(__file__).resolve().parents[1] / "sql"


class FakeBigQuery:
    dialect = "bigquery"

    def table_ref(self, layer, name):
        return f"`mi-proyecto.rrhh_{layer}.{name}`"


MODELS = discover(SQL_DIR)


@pytest.mark.parametrize("name", sorted(MODELS))
def test_modelo_compila_para_bigquery(name):
    sql = compile_model(MODELS[name], FakeBigQuery(), MODELS)
    assert "{{" not in sql
    assert f"`mi-proyecto.rrhh_{MODELS[name].layer}.{name}`" in sql
    sqlglot.parse_one(sql, read="bigquery")


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.name)
def test_chequeo_compila_para_bigquery(check):
    ref, source = make_resolvers(FakeBigQuery(), MODELS)
    sql = render(check_sql(check, ref(check.model), ref), "bigquery", ref, source)
    sqlglot.parse_one(sql, read="bigquery")
