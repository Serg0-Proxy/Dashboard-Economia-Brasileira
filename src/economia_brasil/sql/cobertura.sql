-- Visão geral: cada série do catálogo com a cobertura dos dados carregados.
SELECT s.id, s.sistema, s.status, c.linhas, c.primeira, c.ultima
FROM series s
LEFT JOIN v_cobertura c ON c.serie_id = s.id
ORDER BY s.grupo, s.id;
