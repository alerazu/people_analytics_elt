-- Ausencias: tipa las fechas, quita duplicados exactos y descarta registros
-- inválidos (fecha imposible, fin antes del inicio o empleado inexistente).
-- El chequeo ausencias_descartadas_en_staging informa cuántos se descartaron.
WITH tipado AS (
    SELECT DISTINCT
        TRIM(id_ausencia)                     AS id_ausencia,
        TRIM(id_empleado)                     AS id_empleado,
        LOWER(TRIM(tipo_ausencia))            AS tipo_ausencia,
        {{ safe_cast(fecha_inicio, 'date') }} AS fecha_inicio,
        {{ safe_cast(fecha_fin, 'date') }}    AS fecha_fin
    FROM {{ source('ausencias') }}
)

SELECT a.*
FROM tipado AS a
INNER JOIN {{ ref('stg_empleados') }} AS e
    ON a.id_empleado = e.id_empleado
WHERE a.fecha_inicio IS NOT NULL
  AND a.fecha_fin IS NOT NULL
  AND a.fecha_fin >= a.fecha_inicio
