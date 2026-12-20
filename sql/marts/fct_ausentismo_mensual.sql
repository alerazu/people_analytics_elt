-- Días de ausencia y tasa de ausentismo por mes, área y tipo de ausencia.
-- Una ausencia que cruza de un mes a otro se reparte según los días de cada mes.
WITH cruce AS (
    SELECT
        c.mes,
        e.codigo_area,
        au.tipo_ausencia,
        GREATEST(au.fecha_inicio, c.mes_inicio) AS desde,
        LEAST(au.fecha_fin, c.mes_fin)          AS hasta
    FROM {{ ref('stg_ausencias') }} AS au
    INNER JOIN {{ ref('dim_empleado') }} AS e
        ON au.id_empleado = e.id_empleado
    CROSS JOIN {{ ref('stg_calendario') }} AS c
    WHERE au.fecha_inicio <= c.mes_fin
      AND au.fecha_fin >= c.mes_inicio
),

agregado AS (
    SELECT
        mes,
        codigo_area,
        tipo_ausencia,
        COUNT(*)                             AS ausencias,
        SUM({{ dias_entre(desde, hasta) }} + 1) AS dias_ausencia
    FROM cruce
    GROUP BY mes, codigo_area, tipo_ausencia
)

SELECT
    ag.mes,
    ag.codigo_area,
    h.nombre_area,
    ag.tipo_ausencia,
    ag.ausencias,
    ag.dias_ausencia,
    h.headcount_cierre,
    ROUND(
        100.0 * ag.dias_ausencia
        / NULLIF(h.headcount_cierre * ({{ dias_entre(c.mes_inicio, c.mes_fin) }} + 1), 0),
        2
    ) AS tasa_ausentismo_pct
FROM agregado AS ag
INNER JOIN {{ ref('fct_headcount_mensual') }} AS h
    ON ag.mes = h.mes AND ag.codigo_area = h.codigo_area
INNER JOIN {{ ref('stg_calendario') }} AS c
    ON ag.mes = c.mes
