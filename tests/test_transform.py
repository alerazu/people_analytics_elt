from pathlib import Path

import pytest

from rrhh_pipeline.transform import Model, discover, execution_order, render, split_args

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"


def _render(sql, dialect):
    return render(sql, dialect, ref=lambda n: f"<{n}>", source=lambda n: f"<raw.{n}>")


def test_split_args_respeta_parentesis():
    assert split_args("NULLIF(TRIM(x), ''), 'date'") == ["NULLIF(TRIM(x), '')", "'date'"]


@pytest.mark.parametrize(
    ("dialect", "esperado"),
    [
        ("duckdb", "TRY_CAST(fecha AS DATE)"),
        ("bigquery", "SAFE_CAST(fecha AS DATE)"),
    ],
)
def test_safe_cast_por_dialecto(dialect, esperado):
    assert _render("{{ safe_cast(fecha, 'date') }}", dialect) == esperado


def test_dias_entre_por_dialecto():
    assert _render("{{ dias_entre(a, b) }}", "duckdb") == "DATE_DIFF('day', a, b)"
    assert _render("{{ dias_entre(a, b) }}", "bigquery") == "DATE_DIFF(b, a, DAY)"


def test_ref_y_source():
    sql = "SELECT * FROM {{ ref('stg_x') }} JOIN {{ source('y') }}"
    assert _render(sql, "duckdb") == "SELECT * FROM <stg_x> JOIN <raw.y>"


def test_macro_desconocida_falla():
    with pytest.raises(ValueError, match="Macro desconocida"):
        _render("{{ inventada(x) }}", "duckdb")


def test_orden_respeta_dependencias():
    order = execution_order(discover(SQL_DIR))
    assert order.index("stg_empleados") < order.index("stg_ausencias")
    assert order.index("dim_empleado") < order.index("fct_headcount_mensual")
    assert order.index("fct_headcount_mensual") < order.index("fct_ausentismo_mensual")


def test_ciclo_es_detectado():
    models = {
        "a": Model("a", "marts", "", frozenset({"b"})),
        "b": Model("b", "marts", "", frozenset({"a"})),
    }
    with pytest.raises(Exception, match="cycle"):
        execution_order(models)
