"""Mini motor de transformaciones al estilo dbt.

Cada archivo sql/<capa>/<modelo>.sql es un SELECT. Dentro se puede usar:

    {{ source('empleados') }}           tabla cruda de la capa raw
    {{ ref('stg_empleados') }}          otro modelo (define la dependencia)
    {{ safe_cast(col, 'date') }}        cast que devuelve NULL si falla
    {{ dias_entre(desde, hasta) }}      días entre dos fechas

Las macros resuelven las diferencias entre DuckDB y BigQuery, así el mismo SQL
corre en los dos. El orden de ejecución sale de los ref(), como un DAG.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from graphlib import TopologicalSorter
from pathlib import Path

MACRO_RE = re.compile(r"\{\{\s*(\w+)\((.*?)\)\s*\}\}", re.DOTALL)

TYPES = {
    "duckdb": {"date": "DATE", "timestamp": "TIMESTAMP", "int": "BIGINT", "float": "DOUBLE"},
    "bigquery": {"date": "DATE", "timestamp": "TIMESTAMP", "int": "INT64", "float": "FLOAT64"},
}


@dataclass(frozen=True)
class Model:
    name: str
    layer: str
    sql: str
    depends_on: frozenset[str]


def split_args(text: str) -> list[str]:
    """Separa argumentos por comas de primer nivel: 'f(a, b), c' -> ['f(a, b)', 'c']."""
    args, depth, actual = [], 0, ""
    for ch in text:
        if ch == "," and depth == 0:
            args.append(actual.strip())
            actual = ""
            continue
        depth += {"(": 1, ")": -1}.get(ch, 0)
        actual += ch
    if actual.strip():
        args.append(actual.strip())
    return args


def _literal(arg: str) -> str:
    return arg.strip().strip("'\"")


def render(sql: str, dialect: str, ref: Callable[[str], str], source: Callable[[str], str]) -> str:
    """Reemplaza las macros {{ ... }} por SQL del dialecto indicado."""

    def replace(match: re.Match) -> str:
        macro, args = match.group(1), split_args(match.group(2))
        if macro == "ref":
            return ref(_literal(args[0]))
        if macro == "source":
            return source(_literal(args[0]))
        if macro == "safe_cast":
            sql_type = TYPES[dialect][_literal(args[1]).lower()]
            fn = "TRY_CAST" if dialect == "duckdb" else "SAFE_CAST"
            return f"{fn}({args[0]} AS {sql_type})"
        if macro == "dias_entre":
            desde, hasta = args
            if dialect == "duckdb":
                return f"DATE_DIFF('day', {desde}, {hasta})"
            return f"DATE_DIFF({hasta}, {desde}, DAY)"
        raise ValueError(f"Macro desconocida: {macro}")

    return MACRO_RE.sub(replace, sql)


def discover(sql_dir: Path) -> dict[str, Model]:
    models = {}
    for path in sorted(sql_dir.glob("*/*.sql")):
        sql = path.read_text(encoding="utf-8")
        deps = {
            _literal(split_args(m.group(2))[0])
            for m in MACRO_RE.finditer(sql)
            if m.group(1) == "ref"
        }
        models[path.stem] = Model(path.stem, path.parent.name, sql, frozenset(deps))
    for model in models.values():
        missing = model.depends_on - models.keys()
        if missing:
            raise ValueError(f"{model.name} usa ref() a modelos que no existen: {missing}")
    return models


def execution_order(models: dict[str, Model]) -> list[str]:
    """Orden topológico: cada modelo corre después de los que referencia."""
    graph = {name: m.depends_on for name, m in models.items()}
    return list(TopologicalSorter(graph).static_order())


def make_resolvers(backend, models: dict[str, Model]):
    def ref(name: str) -> str:
        return backend.table_ref(models[name].layer, name)

    def source(name: str) -> str:
        return backend.table_ref("raw", name)

    return ref, source


def compile_model(model: Model, backend, models: dict[str, Model]) -> str:
    ref, source = make_resolvers(backend, models)
    select = render(model.sql, backend.dialect, ref, source)
    return f"CREATE OR REPLACE TABLE {ref(model.name)} AS\n{select}"


def run_models(backend, sql_dir: Path) -> list[str]:
    """Construye todos los modelos en orden. Devuelve los nombres ejecutados."""
    models = discover(sql_dir)
    order = execution_order(models)
    for name in order:
        backend.execute(compile_model(models[name], backend, models))
    return order
