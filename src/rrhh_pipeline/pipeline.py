"""Orquesta una ejecución completa: extraer -> cargar raw -> transformar -> validar.

Cada ejecución tiene un run_id. Queda registrado en las filas crudas, en la tabla
ops.ejecuciones (cuántas filas tenía cada tabla) y en ops.resultados_calidad.
Con eso se puede responder "¿de qué carga sale este número?" (trazabilidad).
"""

from __future__ import annotations

import csv
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from rrhh_pipeline.generate import COLUMNAS, generate_all
from rrhh_pipeline.quality import CheckResult, run_checks
from rrhh_pipeline.transform import discover, make_resolvers, run_models

ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = ROOT / "sql"
DATA_DIR = ROOT / "data"
METADATA = ["_run_id", "_cargado_en", "_archivo_origen"]


@dataclass
class RunSummary:
    run_id: str
    status: str
    row_counts: dict[str, int]
    results: list[CheckResult]

    @property
    def errors(self) -> list[CheckResult]:
        return [r for r in self.results if not r.passed and r.check.severity == "error"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def extract(data_dir: Path, seed: int) -> dict[str, Path]:
    """Extrae los archivos de origen. Aquí se generan; en la vida real vendrían de una API."""
    paths = {t: data_dir / f"{t}.csv" for t in COLUMNAS}
    if not all(p.exists() for p in paths.values()):
        paths = generate_all(data_dir, seed=seed)
    return paths


def load_raw(backend, paths: dict[str, Path], run_id: str) -> None:
    """Carga cada CSV tal cual (todo como texto) y le agrega columnas de linaje."""
    loaded_at = _now()
    for table, path in paths.items():
        with path.open(encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader)
            rows = [row + [run_id, loaded_at, path.name] for row in reader]
        backend.load_raw(table, header + METADATA, rows)


def run(backend, data_dir: Path = DATA_DIR, sql_dir: Path = SQL_DIR, seed: int = 42) -> RunSummary:
    run_id, started = uuid.uuid4().hex[:12], _now()
    backend.setup()
    paths = extract(data_dir, seed)
    load_raw(backend, paths, run_id)
    built = run_models(backend, sql_dir)
    results = run_checks(backend, sql_dir)

    ref, source = make_resolvers(backend, discover(sql_dir))
    counts = {f"raw.{t}": backend.query(f"SELECT COUNT(*) FROM {source(t)}")[0][0] for t in paths}
    counts |= {m: backend.query(f"SELECT COUNT(*) FROM {ref(m)}")[0][0] for m in built}

    summary = RunSummary(run_id, "ok", counts, results)
    if summary.errors:
        summary.status = "fallido"

    backend.append_rows(
        "ops",
        "resultados_calidad",
        [
            ("run_id", "STRING"),
            ("chequeo", "STRING"),
            ("tabla", "STRING"),
            ("severidad", "STRING"),
            ("filas_fallidas", "INT64"),
            ("estado", "STRING"),
        ],
        [
            [
                run_id,
                r.check.name,
                r.check.model,
                r.check.severity,
                r.failing_rows,
                "ok" if r.passed else "falla",
            ]
            for r in results
        ],
    )
    backend.append_rows(
        "ops",
        "ejecuciones",
        [
            ("run_id", "STRING"),
            ("destino", "STRING"),
            ("iniciado_en", "STRING"),
            ("terminado_en", "STRING"),
            ("estado", "STRING"),
            ("filas_por_tabla", "STRING"),
        ],
        [[run_id, backend.dialect, started, _now(), summary.status, json.dumps(counts)]],
    )
    return summary
