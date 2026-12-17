-- Expectativa do Focus x realizado, por indicador e ano.
SELECT serie_id, ano, data_inicio, esperado_inicio, data_fim, esperado_fim, realizado, erro_inicio, erro_fim
FROM v_expectativa_realizado
WHERE (:serie_id IS NULL OR serie_id = :serie_id)
ORDER BY serie_id, ano;
