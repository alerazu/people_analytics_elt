"""Genera datos sintéticos de RRHH.

No hay personas reales: los empleados son ids (E0001, E0002...) sin nombre ni RUT.
Los datos traen errores a propósito (duplicados, códigos sucios, fechas imposibles,
empleados inexistentes) para que la capa staging tenga algo real que limpiar.
"""

from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

AREAS = [
    ("PER", "Personas"),
    ("FIN", "Finanzas"),
    ("VEN", "Ventas"),
    ("TEC", "Tecnología"),
    ("OPE", "Operaciones"),
    ("ATC", "Atención al Cliente"),
    ("MKT", "Marketing"),
]
CARGOS = ["Analista", "Ejecutivo", "Especialista", "Jefe", "Asistente"]
MOTIVOS = ["renuncia", "despido", "fin_contrato"]
TIPOS_AUSENCIA = ["vacaciones", "licencia_medica", "permiso"]

INICIO = date(2024, 1, 1)
FIN = date(2025, 12, 31)

COLUMNAS = {
    "areas": ["codigo_area", "nombre_area"],
    "calendario": ["mes", "mes_inicio", "mes_fin"],
    "empleados": [
        "id_empleado",
        "codigo_area",
        "cargo",
        "tipo_contrato",
        "fecha_ingreso",
        "fecha_termino",
        "motivo_termino",
        "actualizado_en",
    ],
    "ausencias": ["id_ausencia", "id_empleado", "tipo_ausencia", "fecha_inicio", "fecha_fin"],
}


def _fecha_entre(rng: random.Random, desde: date, hasta: date) -> date:
    return desde + timedelta(days=rng.randint(0, (hasta - desde).days))


def _meses(desde: date, hasta: date) -> list[list[str]]:
    filas, actual = [], desde.replace(day=1)
    while actual <= hasta:
        siguiente = (actual.replace(day=28) + timedelta(days=4)).replace(day=1)
        fin_mes = siguiente - timedelta(days=1)
        filas.append([actual.strftime("%Y-%m"), actual.isoformat(), fin_mes.isoformat()])
        actual = siguiente
    return filas


def _empleados(rng: random.Random, n: int) -> list[dict]:
    empleados = []
    for i in range(1, n + 1):
        # 60% ya trabajaba antes del periodo; el resto ingresa durante 2024-2025.
        if rng.random() < 0.6:
            ingreso = _fecha_entre(rng, date(2018, 1, 1), date(2023, 12, 31))
        else:
            ingreso = _fecha_entre(rng, INICIO, date(2025, 10, 31))
        termino, motivo = "", ""
        if rng.random() < 0.25:
            desde = max(ingreso + timedelta(days=30), INICIO)
            if desde < FIN:
                termino = _fecha_entre(rng, desde, FIN).isoformat()
                motivo = rng.choice(MOTIVOS)
        empleados.append(
            {
                "id_empleado": f"E{i:04d}",
                "codigo_area": rng.choice(AREAS)[0],
                "cargo": rng.choice(CARGOS),
                "tipo_contrato": rng.choice(["indefinido", "indefinido", "plazo_fijo"]),
                "fecha_ingreso": ingreso.isoformat(),
                "fecha_termino": termino,
                "motivo_termino": motivo,
                "actualizado_en": datetime(2025, 12, 31, 23, 0).isoformat(),
            }
        )
    return empleados


def _ensuciar_empleados(rng: random.Random, empleados: list[dict]) -> list[dict]:
    filas = [dict(e) for e in empleados]
    # Códigos de área con espacios y minúsculas, como llegan desde un formulario.
    for fila in rng.sample(filas, k=len(filas) // 20):
        fila["codigo_area"] = f" {fila['codigo_area'].lower()} "
    # Versiones antiguas del mismo empleado: el sistema origen exporta el historial.
    for fila in rng.sample(empleados, k=10):
        antigua = dict(fila, cargo="Practicante", actualizado_en="2023-06-30T09:00:00")
        filas.append(antigua)
    rng.shuffle(filas)
    return filas


def _ausencias(rng: random.Random, empleados: list[dict], n: int) -> list[dict]:
    filas = []
    for i in range(1, n + 1):
        emp = rng.choice(empleados)
        desde = max(date.fromisoformat(emp["fecha_ingreso"]), INICIO)
        hasta = date.fromisoformat(emp["fecha_termino"]) if emp["fecha_termino"] else FIN
        if desde >= hasta:
            continue
        inicio = _fecha_entre(rng, desde, hasta)
        fin = min(inicio + timedelta(days=rng.randint(0, 14)), hasta)
        filas.append(
            {
                "id_ausencia": f"A{i:05d}",
                "id_empleado": emp["id_empleado"],
                "tipo_ausencia": rng.choice(TIPOS_AUSENCIA),
                "fecha_inicio": inicio.isoformat(),
                "fecha_fin": fin.isoformat(),
            }
        )
    # Errores típicos de origen, en cantidades conocidas para poder testearlos.
    for fila in filas[:5]:  # fin antes del inicio
        fila["fecha_fin"] = (
            date.fromisoformat(fila["fecha_inicio"]) - timedelta(days=3)
        ).isoformat()
    for fila in filas[5:8]:  # fecha imposible
        fila["fecha_inicio"] = "2025-02-30"
    for fila in filas[8:12]:  # empleado que no existe
        fila["id_empleado"] = "E9999"
    filas.extend(dict(f) for f in filas[20:25])  # duplicados exactos
    rng.shuffle(filas)
    return filas


def _escribir(path: Path, columnas: list[str], filas: list) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(columnas)
        for fila in filas:
            writer.writerow([fila[c] for c in columnas] if isinstance(fila, dict) else fila)


def generate_all(out_dir: Path, seed: int = 42, n_empleados: int = 400) -> dict[str, Path]:
    """Escribe los 4 CSV de origen en out_dir y devuelve sus rutas. Es determinista."""
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    empleados = _empleados(rng, n_empleados)
    datos = {
        "areas": [list(a) for a in AREAS],
        "calendario": _meses(INICIO, FIN),
        "empleados": _ensuciar_empleados(rng, empleados),
        "ausencias": _ausencias(rng, empleados, n=1200),
    }
    rutas = {}
    for tabla, filas in datos.items():
        rutas[tabla] = out_dir / f"{tabla}.csv"
        _escribir(rutas[tabla], COLUMNAS[tabla], filas)
    return rutas
