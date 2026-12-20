"""Chequeos de calidad de datos (el "contrato" de cada tabla).

Cada chequeo es una consulta que cuenta filas que NO cumplen la regla.
0 filas = pasa. Severidad "error" detiene el pipeline; "warn" solo avisa.
"""

from __future__ import annotations

from dataclasses import dataclass

from rrhh_pipeline.transform import discover, make_resolvers, render


@dataclass(frozen=True)
class Check:
    name: str
    model: str
    kind: str  # not_null | unique | accepted_values | relationship | expression | sql
    column: str = ""
    values: tuple[str, ...] = ()
    to: str = ""  # relationship: "modelo.columna"
    sql: str = ""  # expression (condición que debe cumplirse) o sql (consulta completa)
    severity: str = "error"


@dataclass(frozen=True)
class CheckResult:
    check: Check
    failing_rows: int

    @property
    def passed(self) -> bool:
        return self.failing_rows == 0


CHECKS = [
    # Empleados
    Check("empleado_id_no_nulo", "stg_empleados", "not_null", column="id_empleado"),
    Check("empleado_id_unico", "stg_empleados", "unique", column="id_empleado"),
    Check(
        "empleado_area_existe",
        "stg_empleados",
        "relationship",
        column="codigo_area",
        to="stg_areas.codigo_area",
    ),
    Check(
        "empleado_contrato_valido",
        "stg_empleados",
        "accepted_values",
        column="tipo_contrato",
        values=("indefinido", "plazo_fijo"),
    ),
    Check(
        "empleado_motivo_valido",
        "stg_empleados",
        "accepted_values",
        column="motivo_termino",
        values=("renuncia", "despido", "fin_contrato"),
    ),
    Check(
        "empleado_termino_despues_ingreso",
        "stg_empleados",
        "expression",
        sql="fecha_termino IS NULL OR fecha_termino >= fecha_ingreso",
    ),
    Check(
        "empleado_termino_con_motivo",
        "stg_empleados",
        "expression",
        sql="(fecha_termino IS NULL) = (motivo_termino IS NULL)",
    ),
    # Ausencias
    Check("ausencia_id_unico", "stg_ausencias", "unique", column="id_ausencia"),
    Check(
        "ausencia_empleado_existe",
        "stg_ausencias",
        "relationship",
        column="id_empleado",
        to="stg_empleados.id_empleado",
    ),
    Check(
        "ausencia_tipo_valido",
        "stg_ausencias",
        "accepted_values",
        column="tipo_ausencia",
        values=("vacaciones", "licencia_medica", "permiso"),
    ),
    Check(
        "ausencias_descartadas_en_staging",
        "stg_ausencias",
        "sql",
        severity="warn",
        sql="SELECT (SELECT COUNT(*) FROM {{ source('ausencias') }})"
        " - (SELECT COUNT(*) FROM {{ ref('stg_ausencias') }})",
    ),
    # Marts
    Check("headcount_grano_unico", "fct_headcount_mensual", "unique", column="mes, codigo_area"),
    Check(
        "headcount_no_negativo", "fct_headcount_mensual", "expression", sql="headcount_cierre >= 0"
    ),
    Check(
        "rotacion_en_rango",
        "fct_headcount_mensual",
        "expression",
        sql="tasa_rotacion_pct IS NULL OR tasa_rotacion_pct BETWEEN 0 AND 100",
    ),
    Check(
        "headcount_cuadra_con_dim_empleado",
        "fct_headcount_mensual",
        "sql",
        sql="SELECT ABS("
        "(SELECT SUM(headcount_cierre) FROM {{ ref('fct_headcount_mensual') }}"
        " WHERE mes = (SELECT MAX(mes) FROM {{ ref('fct_headcount_mensual') }}))"
        " - (SELECT COUNT(*) FROM {{ ref('dim_empleado') }} WHERE activo))",
    ),
]


def check_sql(check: Check, table: str, ref) -> str:
    if check.kind == "not_null":
        return f"SELECT COUNT(*) FROM {table} WHERE {check.column} IS NULL"
    if check.kind == "unique":
        return (
            f"SELECT COUNT(*) FROM (SELECT {check.column} FROM {table}"
            f" GROUP BY {check.column} HAVING COUNT(*) > 1) AS d"
        )
    if check.kind == "accepted_values":
        values = ", ".join(f"'{v}'" for v in check.values)
        return f"SELECT COUNT(*) FROM {table} WHERE {check.column} NOT IN ({values})"
    if check.kind == "relationship":
        parent, parent_col = check.to.split(".")
        return (
            f"SELECT COUNT(*) FROM {table} AS c LEFT JOIN {ref(parent)} AS p"
            f" ON c.{check.column} = p.{parent_col}"
            f" WHERE c.{check.column} IS NOT NULL AND p.{parent_col} IS NULL"
        )
    if check.kind == "expression":
        return f"SELECT COUNT(*) FROM {table} WHERE NOT ({check.sql})"
    if check.kind == "sql":
        return check.sql
    raise ValueError(f"Tipo de chequeo desconocido: {check.kind}")


def run_checks(backend, sql_dir, checks: list[Check] | None = None) -> list[CheckResult]:
    models = discover(sql_dir)
    ref, source = make_resolvers(backend, models)
    results = []
    for check in checks or CHECKS:
        sql = render(check_sql(check, ref(check.model), ref), backend.dialect, ref, source)
        (count,) = backend.query(sql)[0]
        results.append(CheckResult(check, int(count or 0)))
    return results
