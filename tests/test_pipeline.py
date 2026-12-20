import json

from rrhh_pipeline import pipeline
from rrhh_pipeline.quality import Check, run_checks


def _uno(backend, sql):
    return backend.query(sql)[0][0]


def test_pipeline_termina_ok(ejecutado):
    _, summary = ejecutado
    assert summary.status == "ok"
    assert summary.errors == []


def test_staging_deja_una_fila_por_empleado(ejecutado):
    backend, _ = ejecutado
    raw = _uno(backend, "SELECT COUNT(DISTINCT TRIM(id_empleado)) FROM raw.empleados")
    assert _uno(backend, "SELECT COUNT(*) FROM staging.stg_empleados") == raw
    # Se queda con la versión más reciente, no con la del historial.
    assert (
        _uno(backend, "SELECT COUNT(*) FROM staging.stg_empleados WHERE cargo = 'Practicante'") == 0
    )


def test_staging_descarta_ausencias_invalidas(ejecutado):
    backend, summary = ejecutado
    # 5 duplicados + 5 con fin antes del inicio + 3 fechas imposibles + 4 sin empleado
    assert summary.row_counts["raw.ausencias"] - summary.row_counts["stg_ausencias"] == 17
    aviso = next(r for r in summary.results if r.check.name == "ausencias_descartadas_en_staging")
    assert aviso.failing_rows == 17 and aviso.check.severity == "warn"


def test_codigos_de_area_quedan_normalizados(ejecutado):
    backend, _ = ejecutado
    assert _uno(backend, "SELECT COUNT(*) FROM marts.dim_empleado WHERE nombre_area IS NULL") == 0


def test_headcount_tiene_todos_los_meses_y_areas(ejecutado):
    backend, _ = ejecutado
    assert _uno(backend, "SELECT COUNT(*) FROM marts.fct_headcount_mensual") == 24 * 7


def test_movimientos_cuadran_con_empleados(ejecutado):
    backend, _ = ejecutado
    egresos = _uno(backend, "SELECT SUM(egresos) FROM marts.fct_headcount_mensual")
    terminos = _uno(backend, "SELECT COUNT(*) FROM marts.dim_empleado WHERE NOT activo")
    assert egresos == terminos


def test_es_idempotente(backend, tmp_path):
    consulta = "SELECT SUM(headcount_cierre), SUM(dias_ausencia) FROM marts.fct_ausentismo_mensual"
    pipeline.run(backend, data_dir=tmp_path)
    primera = backend.query(consulta)
    pipeline.run(backend, data_dir=tmp_path)
    assert backend.query(consulta) == primera


def test_registra_trazabilidad(ejecutado):
    backend, summary = ejecutado
    run_id, estado, filas = backend.query(
        "SELECT run_id, estado, filas_por_tabla FROM ops.ejecuciones"
    )[0]
    assert (run_id, estado) == (summary.run_id, "ok")
    assert json.loads(filas)["stg_empleados"] == summary.row_counts["stg_empleados"]
    assert _uno(backend, f"SELECT COUNT(*) FROM raw.empleados WHERE _run_id <> '{run_id}'") == 0
    assert _uno(backend, "SELECT COUNT(*) FROM ops.resultados_calidad") == len(summary.results)


def test_chequeo_detecta_duplicados(ejecutado):
    backend, _ = ejecutado
    backend.execute("INSERT INTO staging.stg_empleados SELECT * FROM staging.stg_empleados LIMIT 1")
    check = Check("empleado_id_unico", "stg_empleados", "unique", column="id_empleado")
    (resultado,) = run_checks(backend, pipeline.SQL_DIR, [check])
    assert not resultado.passed and resultado.failing_rows == 1
