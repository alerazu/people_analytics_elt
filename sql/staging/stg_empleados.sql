-- Empleados: tipa las fechas, normaliza códigos y deja una sola fila por
-- empleado (la versión más reciente), porque el origen exporta el historial.
WITH tipado AS (
    SELECT
        TRIM(id_empleado)                                        AS id_empleado,
        UPPER(TRIM(codigo_area))                                 AS codigo_area,
        TRIM(cargo)                                              AS cargo,
        LOWER(TRIM(tipo_contrato))                               AS tipo_contrato,
        {{ safe_cast(fecha_ingreso, 'date') }}                   AS fecha_ingreso,
        {{ safe_cast(NULLIF(TRIM(fecha_termino), ''), 'date') }} AS fecha_termino,
        NULLIF(LOWER(TRIM(motivo_termino)), '')                  AS motivo_termino,
        {{ safe_cast(actualizado_en, 'timestamp') }}             AS actualizado_en,
        _run_id
    FROM {{ source('empleados') }}
),

versiones AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY id_empleado ORDER BY actualizado_en DESC) AS version
    FROM tipado
)

SELECT
    id_empleado,
    codigo_area,
    cargo,
    tipo_contrato,
    fecha_ingreso,
    fecha_termino,
    motivo_termino,
    actualizado_en,
    _run_id
FROM versiones
WHERE version = 1
