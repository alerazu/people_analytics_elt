-- Dimensión de empleados lista para BI: con nombre de área, estado y antigüedad
-- a la fecha de corte (último día del periodo).
SELECT
    e.id_empleado,
    e.codigo_area,
    a.nombre_area,
    e.cargo,
    e.tipo_contrato,
    e.fecha_ingreso,
    e.fecha_termino,
    e.motivo_termino,
    e.fecha_termino IS NULL AS activo,
    {{ dias_entre(e.fecha_ingreso, COALESCE(e.fecha_termino, c.fecha_corte)) }} AS antiguedad_dias
FROM {{ ref('stg_empleados') }} AS e
LEFT JOIN {{ ref('stg_areas') }} AS a
    ON e.codigo_area = a.codigo_area
CROSS JOIN (SELECT MAX(mes_fin) AS fecha_corte FROM {{ ref('stg_calendario') }}) AS c
