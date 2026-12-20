"""Línea de comandos.

rrhh-pipeline generar                          # solo crea los CSV de origen
rrhh-pipeline ejecutar --target duckdb         # pipeline completo, local
rrhh-pipeline ejecutar --target bigquery --project mi-proyecto
"""

from __future__ import annotations

import argparse
import os

from rrhh_pipeline import pipeline
from rrhh_pipeline.generate import generate_all


def _backend(args):
    if args.target == "duckdb":
        from rrhh_pipeline.backends import DuckDBBackend

        return DuckDBBackend(args.duckdb_path)
    from rrhh_pipeline.backends import BigQueryBackend

    project = args.project or os.environ.get("GCP_PROJECT")
    if not project:
        raise SystemExit("Falta --project o la variable GCP_PROJECT")
    return BigQueryBackend(project, location=args.location)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rrhh-pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generar", help="Genera los CSV sintéticos en data/")
    gen.add_argument("--seed", type=int, default=42)

    run = sub.add_parser("ejecutar", help="Corre el pipeline completo")
    run.add_argument("--target", choices=["duckdb", "bigquery"], default="duckdb")
    run.add_argument("--duckdb-path", default=str(pipeline.ROOT / "rrhh.duckdb"))
    run.add_argument("--project", help="Proyecto de Google Cloud (o variable GCP_PROJECT)")
    run.add_argument("--location", default="US")
    run.add_argument("--seed", type=int, default=42)

    args = parser.parse_args(argv)
    if args.command == "generar":
        for table, path in generate_all(pipeline.DATA_DIR, seed=args.seed).items():
            print(f"{table:<12} {path}")
        return 0

    summary = pipeline.run(_backend(args), seed=args.seed)
    print(f"Ejecución {summary.run_id} en {args.target}: {summary.status}\n")
    for table, count in summary.row_counts.items():
        print(f"  {table:<28} {count:>6} filas")
    print()
    for r in summary.results:
        mark = "OK " if r.passed else ("WARN" if r.check.severity == "warn" else "FALLA")
        detail = "" if r.passed else f"  ({r.failing_rows} filas)"
        print(f"  [{mark:<5}] {r.check.name}{detail}")
    return 1 if summary.errors else 0
