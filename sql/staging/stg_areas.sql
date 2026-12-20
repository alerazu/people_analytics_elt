-- Áreas de la empresa, con el código normalizado.
SELECT DISTINCT
    UPPER(TRIM(codigo_area)) AS codigo_area,
    TRIM(nombre_area)        AS nombre_area
FROM {{ source('areas') }}
