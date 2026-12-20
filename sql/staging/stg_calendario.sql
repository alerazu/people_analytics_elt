-- Un registro por mes del periodo analizado.
SELECT
    mes,
    {{ safe_cast(mes_inicio, 'date') }} AS mes_inicio,
    {{ safe_cast(mes_fin, 'date') }}    AS mes_fin
FROM {{ source('calendario') }}
