import csv

from rrhh_pipeline.generate import COLUMNAS, generate_all


def _leer(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_es_determinista(tmp_path):
    a = generate_all(tmp_path / "a", seed=7)
    b = generate_all(tmp_path / "b", seed=7)
    for tabla in COLUMNAS:
        assert a[tabla].read_bytes() == b[tabla].read_bytes()


def test_columnas_esperadas(tmp_path):
    for tabla, path in generate_all(tmp_path).items():
        with path.open(encoding="utf-8") as f:
            assert next(csv.reader(f)) == COLUMNAS[tabla]


def test_trae_errores_para_limpiar(tmp_path):
    rutas = generate_all(tmp_path)
    empleados = _leer(rutas["empleados"])
    ausencias = _leer(rutas["ausencias"])

    ids = [e["id_empleado"] for e in empleados]
    assert len(ids) - len(set(ids)) == 10  # versiones antiguas duplicadas
    assert any(e["codigo_area"] != e["codigo_area"].strip() for e in empleados)
    assert sum(a["id_empleado"] == "E9999" for a in ausencias) == 4
    assert sum(a["fecha_inicio"] == "2025-02-30" for a in ausencias) == 3
