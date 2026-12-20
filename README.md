# People Analytics ELT · DuckDB y BigQuery

Pipeline ELT en Python y SQL que toma datos de RRHH (empleados, áreas y ausencias),
los carga a un data warehouse en tres capas y entrega indicadores listos para BI:
dotación mensual, rotación y ausentismo por área.

Corre igual en **DuckDB** (local, sin cuenta de nada) y en **BigQuery** (gratis con el
sandbox). Incluye chequeos de calidad de datos, trazabilidad por ejecución, tests con
pytest y CI con GitHub Actions.

> Los datos son sintéticos: no hay personas reales, solo ids como `E0001`. Traen errores
> a propósito (duplicados, códigos sucios, fechas imposibles) para que la limpieza sea real.

## Arquitectura

```
 Origen (CSV)          raw                 staging                 marts
┌─────────────┐   ┌─────────────┐   ┌──────────────────┐   ┌────────────────────────┐
│ empleados   │──▶│ texto tal   │──▶│ tipado, limpio,  │──▶│ dim_empleado           │
│ areas       │   │ cual llega  │   │ deduplicado      │   │ fct_headcount_mensual  │
│ ausencias   │   │ + _run_id   │   │                  │   │ fct_ausentismo_mensual │
│ calendario  │   │ + _cargado_en│  │                  │   │                        │
└─────────────┘   └─────────────┘   └──────────────────┘   └────────────────────────┘
        extract        load              transform (SQL)          ▲
                                                                  │
                         quality: 15 chequeos  ─────────────────────┘
                         ops: ejecuciones y resultados_calidad (trazabilidad)
```

| Capa | Qué tiene | Regla |
|---|---|---|
| `raw` | Los CSV tal como llegan, todo como texto, más `_run_id`, `_cargado_en` y `_archivo_origen` | No se transforma nada. Si algo sale mal, se puede volver a procesar desde aquí |
| `staging` | Tipos correctos, códigos normalizados, una fila por entidad, registros inválidos fuera | Un modelo por tabla de origen |
| `marts` | Tablas para negocio, con grano definido | Lo que consume Power BI, Looker o una API |
| `ops` | `ejecuciones` y `resultados_calidad` | Una fila por ejecución y por chequeo |

En BigQuery cada capa es un dataset (`rrhh_raw`, `rrhh_staging`, `rrhh_marts`, `rrhh_ops`);
en DuckDB es un schema.

### Cómo funciona la transformación

Cada archivo en `sql/<capa>/<modelo>.sql` es un `SELECT`. El motor (`transform.py`,
unas 120 líneas) funciona como una versión mínima de dbt:

- `{{ ref('stg_empleados') }}` apunta a otro modelo y define la dependencia. El orden de
  ejecución sale de esas referencias (un DAG ordenado con `graphlib`).
- `{{ source('empleados') }}` apunta a una tabla de `raw`.
- `{{ safe_cast(col, 'date') }}` y `{{ dias_entre(a, b) }}` traducen lo que cambia entre
  DuckDB y BigQuery (`TRY_CAST` / `SAFE_CAST`, `DATE_DIFF` con otro orden de argumentos).

Así el mismo SQL corre en los dos motores, y cada modelo se materializa con
`CREATE OR REPLACE TABLE`, por lo que volver a correr el pipeline da el mismo resultado.

### Modelos de negocio

| Tabla | Grano | Columnas clave |
|---|---|---|
| `dim_empleado` | Un empleado | área, tipo de contrato, activo, antigüedad en días |
| `fct_headcount_mensual` | Mes y área | dotación al cierre, ingresos, egresos, renuncias, tasa de rotación |
| `fct_ausentismo_mensual` | Mes, área y tipo de ausencia | días de ausencia (repartidos entre meses), tasa de ausentismo |

## Calidad de datos y trazabilidad

`quality.py` define el contrato de cada tabla. Cada chequeo cuenta las filas que no cumplen
la regla: si un chequeo de severidad `error` falla, la ejecución queda `fallido` y el
comando sale con código 1 (lo que detiene un CI o un orquestador).

- **Integridad:** ids no nulos y únicos, toda ausencia apunta a un empleado que existe, todo
  empleado a un área que existe.
- **Dominio:** valores aceptados para tipo de contrato, motivo de término y tipo de ausencia.
- **Reglas de negocio:** la fecha de término no es anterior al ingreso; si hay término hay
  motivo; la rotación está entre 0 y 100.
- **Reconciliación:** la dotación del último mes en `fct_headcount_mensual` es igual a los
  empleados activos en `dim_empleado`.
- **Aviso:** cuántas ausencias se descartaron en staging (hoy 17, todas explicadas).

Cada ejecución deja su `run_id` en las filas crudas y registra en `ops.ejecuciones` cuántas
filas tenía cada tabla, y en `ops.resultados_calidad` el resultado de cada chequeo. Con eso
se puede responder de qué carga salió un número y si pasó sus controles.

## Cómo correrlo

Requisitos: Python 3.10 o superior.

```bash
python -m venv .venv
source .venv/bin/activate          # en Windows: .venv\Scripts\activate
pip install -e ".[dev]"

rrhh-pipeline ejecutar --target duckdb
pytest
```

Salida esperada (resumida):

```
Ejecución 3f2a9c1b7d04 en duckdb: ok
  raw.ausencias                  1205 filas
  stg_ausencias                  1188 filas
  fct_headcount_mensual           168 filas
  ...
  [OK   ] headcount_cuadra_con_dim_empleado
  [WARN ] ausencias_descartadas_en_staging  (17 filas)
```

El resultado queda en `rrhh.duckdb`, que se puede abrir con DuckDB, DBeaver o conectar a
Power BI.

### En BigQuery (sandbox gratuito, sin tarjeta)

1. Entra a la consola de BigQuery con tu cuenta de Google y crea un proyecto. El sandbox se
   activa solo si el proyecto no tiene facturación.
2. Instala la [CLI de Google Cloud](https://cloud.google.com/sdk/docs/install) y autentícate:
   ```bash
   gcloud auth application-default login
   ```
3. Instala el extra de BigQuery y corre:
   ```bash
   pip install -e ".[bigquery]"
   rrhh-pipeline ejecutar --target bigquery --project TU_PROYECTO
   ```
   Para dejar los datos en Santiago, agrega `--location southamerica-west1`.

El pipeline usa solo jobs de carga y `CREATE TABLE AS SELECT`, que el sandbox permite (no
permite `INSERT` ni streaming). En el sandbox las tablas expiran a los 60 días.

## Tests y CI

- `tests/test_transform.py`: macros por dialecto, orden del DAG, detección de ciclos.
- `tests/test_bigquery_sql.py`: compila cada modelo y cada chequeo para BigQuery y los parsea
  con `sqlglot`, para detectar errores de sintaxis sin tener cuenta de Google Cloud.
- `tests/test_pipeline.py`: pipeline completo en DuckDB en memoria: deduplicación, descarte
  de registros inválidos, cuadratura de movimientos, idempotencia, trazabilidad y que un
  chequeo detecte un duplicado inyectado.
- `.github/workflows/ci.yml`: en cada push y pull request corre `ruff`, `pytest` y el
  pipeline completo en Python 3.11 y 3.12.
- `.github/workflows/deploy-bigquery.yml`: despliegue manual a BigQuery que vuelve a correr
  los tests antes de ejecutar.

## Estructura

```
├── sql/
│   ├── staging/      stg_areas, stg_calendario, stg_empleados, stg_ausencias
│   └── marts/        dim_empleado, fct_headcount_mensual, fct_ausentismo_mensual
├── src/rrhh_pipeline/
│   ├── generate.py   datos sintéticos de origen
│   ├── backends.py   DuckDB y BigQuery con la misma interfaz
│   ├── transform.py  macros, DAG y materialización de modelos
│   ├── quality.py    contrato de datos y chequeos
│   ├── pipeline.py   extract, load, transform, quality y registro en ops
│   └── cli.py        comando rrhh-pipeline
└── tests/
```

## Decisiones y siguientes pasos

- **Por qué un motor propio y no dbt:** para que el proyecto se pueda leer entero en una
  tarde y se vea cada pieza (DAG, macros, tests de datos). La estructura de carpetas, `ref()`
  y `source()` son las de dbt, así que migrar es directo.
- **Carga completa en cada ejecución:** el volumen es chico. Con más datos, `staging` pasaría
  a incremental por `actualizado_en` y las tablas de hechos se particionarían por mes.
- **Orquestación:** hoy se lanza por CLI o GitHub Actions. El siguiente paso natural es un DAG
  en Airflow o Cloud Composer que llame a `pipeline.run` y alerte si el estado es `fallido`.
- **Gobierno:** agregar descripciones de columnas a las tablas de BigQuery desde el código y
  etiquetas de sensibilidad para columnas con datos personales.

---
Autor: Luis Alejandro Hernández Narbona · [github.com/alerazu](https://github.com/alerazu)
