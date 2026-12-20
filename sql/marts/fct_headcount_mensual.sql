-- Dotación, ingresos, egresos y rotación por mes y área.
-- Grano: una fila por mes y área (también los meses sin movimiento).
WITH grilla AS (
    SELECT c.mes, c.mes_inicio, c.mes_fin, a.codigo_area, a.nombre_area
    FROM {{ ref('stg_calendario') }} AS c
    CROSS JOIN {{ ref('stg_areas') }} AS a
),

movimientos AS (
    SELECT
        g.mes,
        g.codigo_area,
        SUM(CASE WHEN e.fecha_ingreso <= g.mes_fin
                  AND (e.fecha_termino IS NULL OR e.fecha_termino > g.mes_fin)
                 THEN 1 ELSE 0 END) AS headcount_cierre,
        SUM(CASE WHEN e.fecha_ingreso BETWEEN g.mes_inicio AND g.mes_fin
                 THEN 1 ELSE 0 END) AS ingresos,
        SUM(CASE WHEN e.fecha_termino BETWEEN g.mes_inicio AND g.mes_fin
                 THEN 1 ELSE 0 END) AS egresos,
        SUM(CASE WHEN e.fecha_termino BETWEEN g.mes_inicio AND g.mes_fin
                  AND e.motivo_termino = 'renuncia'
                 THEN 1 ELSE 0 END) AS renuncias
    FROM grilla AS g
    INNER JOIN {{ ref('dim_empleado') }} AS e
        ON g.codigo_area = e.codigo_area
    GROUP BY g.mes, g.codigo_area
)

SELECT
    g.mes,
    g.codigo_area,
    g.nombre_area,
    COALESCE(m.headcount_cierre, 0) AS headcount_cierre,
    COALESCE(m.ingresos, 0)         AS ingresos,
    COALESCE(m.egresos, 0)          AS egresos,
    COALESCE(m.renuncias, 0)        AS renuncias,
    ROUND(100.0 * m.egresos / NULLIF(m.headcount_cierre + m.egresos, 0), 2) AS tasa_rotacion_pct
FROM grilla AS g
LEFT JOIN movimientos AS m
    ON g.mes = m.mes AND g.codigo_area = m.codigo_area
