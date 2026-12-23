-- Esquema do banco analítico. O banco é recriado a cada execução a partir dos CSVs em data/.

CREATE TABLE series (
    id          TEXT PRIMARY KEY,
    nome        TEXT NOT NULL,
    grupo       TEXT NOT NULL,
    fonte       TEXT NOT NULL,
    sistema     TEXT NOT NULL,
    codigo      TEXT NOT NULL,
    frequencia  TEXT NOT NULL,
    unidade     TEXT NOT NULL,
    inicio      TEXT,
    coleta      TEXT NOT NULL,
    url_fonte   TEXT,
    status      TEXT NOT NULL
);

-- Séries de um valor por data (SGS e coleta semimanual da Serasa).
CREATE TABLE valores (
    serie_id TEXT NOT NULL REFERENCES series (id),
    data     TEXT NOT NULL,
    valor    REAL NOT NULL,
    PRIMARY KEY (serie_id, data)
);

-- PIB (SIDRA): uma linha por trimestre e variável.
CREATE TABLE pib (
    serie_id TEXT NOT NULL REFERENCES series (id),
    data     TEXT NOT NULL,
    variavel TEXT NOT NULL,
    valor    REAL NOT NULL,
    PRIMARY KEY (serie_id, data, variavel)
);

-- Balança comercial (Comex Stat), em US$ FOB.
CREATE TABLE balanca (
    serie_id   TEXT NOT NULL REFERENCES series (id),
    data       TEXT NOT NULL,
    exportacao INTEGER NOT NULL,
    importacao INTEGER NOT NULL,
    saldo      INTEGER NOT NULL,
    PRIMARY KEY (serie_id, data)
);

-- Expectativas do Boletim Focus.
CREATE TABLE focus (
    serie_id       TEXT NOT NULL REFERENCES series (id),
    data           TEXT NOT NULL,
    ano_referencia TEXT NOT NULL,
    mediana        REAL NOT NULL,
    media          REAL,
    desvio_padrao  REAL,
    minimo         REAL,
    maximo         REAL,
    respondentes   INTEGER,
    base_calculo   TEXT NOT NULL,
    PRIMARY KEY (serie_id, data, ano_referencia, base_calculo)
);
CREATE INDEX idx_focus_ano ON focus (serie_id, ano_referencia, data);

-- Quantas linhas e que período cada série cobre, seja qual for a tabela de origem.
CREATE VIEW v_cobertura AS
SELECT serie_id, COUNT(*) AS linhas, MIN(data) AS primeira, MAX(data) AS ultima FROM valores GROUP BY serie_id
UNION ALL
SELECT serie_id, COUNT(DISTINCT data), MIN(data), MAX(data) FROM pib GROUP BY serie_id
UNION ALL
SELECT serie_id, COUNT(*), MIN(data), MAX(data) FROM balanca GROUP BY serie_id
UNION ALL
SELECT serie_id, COUNT(DISTINCT data), MIN(data), MAX(data) FROM focus GROUP BY serie_id;

-- Último valor de cada série de um valor por data.
CREATE VIEW v_ultimo_valor AS
SELECT v.serie_id, v.data, v.valor
FROM valores v
JOIN (SELECT serie_id, MAX(data) AS data FROM valores GROUP BY serie_id) m
  ON m.serie_id = v.serie_id AND m.data = v.data;

-- Valor realizado de cada ano, na mesma definição do indicador que o Focus projeta. Só anos completos:
-- o ano em andamento fica sem realizado.
CREATE VIEW v_realizado_anual AS
-- IPCA: variação acumulada em 12 meses divulgada para dezembro.
SELECT 'focus_ipca' AS serie_id, CAST(substr(data, 1, 4) AS INTEGER) AS ano, valor,
       'IPCA em 12 meses de dezembro' AS regra
FROM valores
WHERE serie_id = 'ipca_12m' AND substr(data, 6, 2) = '12'
UNION ALL
-- Selic: meta no último dia do ano.
SELECT 'focus_selic', ano, valor, 'meta Selic no último dia do ano'
FROM (SELECT CAST(substr(data, 1, 4) AS INTEGER) AS ano, valor, data,
             MAX(data) OVER (PARTITION BY substr(data, 1, 4)) AS ultima
      FROM valores WHERE serie_id = 'selic_meta')
WHERE data = ultima AND substr(data, 6, 5) >= '12-28'
UNION ALL
-- Câmbio, até 2020: PTAX do último dia útil do ano.
SELECT 'focus_cambio', ano, valor, 'PTAX do último dia útil do ano'
FROM (SELECT CAST(substr(data, 1, 4) AS INTEGER) AS ano, valor, data,
             MAX(data) OVER (PARTITION BY substr(data, 1, 4)) AS ultima
      FROM valores WHERE serie_id = 'cambio_ptax')
WHERE data = ultima AND substr(data, 6, 5) >= '12-28' AND ano <= 2020
UNION ALL
-- Câmbio, desde 2021: média da PTAX em dezembro (o Focus passou a projetar a média do mês).
SELECT 'focus_cambio', CAST(substr(data, 1, 4) AS INTEGER), AVG(valor), 'média da PTAX em dezembro'
FROM valores
WHERE serie_id = 'cambio_ptax' AND substr(data, 6, 2) = '12' AND CAST(substr(data, 1, 4) AS INTEGER) >= 2021
GROUP BY substr(data, 1, 4)
HAVING MAX(data) >= substr(data, 1, 4) || '-12-28'
UNION ALL
-- PIB: variação acumulada em 4 trimestres, no 4º trimestre (variável 6562 do SIDRA).
SELECT 'focus_pib', CAST(substr(data, 1, 4) AS INTEGER), valor, 'PIB acumulado em 4 trimestres no 4º trimestre'
FROM pib
WHERE serie_id = 'pib_trimestral' AND variavel = '6562' AND substr(data, 6, 2) = '10';

-- Expectativa x realizado por indicador e ano de referência. Usa a base de cálculo 0 do Focus (últimos 30 dias),
-- a que o Banco Central divulga no boletim. esperado_inicio: última mediana antes de 1º de janeiro do ano;
-- esperado_fim: última mediana até 31 de dezembro. Erro = realizado - esperado (ano em andamento: NULL).
CREATE VIEW v_expectativa_realizado AS
WITH base AS (
    SELECT * FROM focus WHERE base_calculo = '0'
),
inicio AS (
    SELECT b.serie_id, CAST(b.ano_referencia AS INTEGER) AS ano, b.data, b.mediana
    FROM base b
    JOIN (SELECT serie_id, ano_referencia, MAX(data) AS data FROM base
          WHERE data < ano_referencia || '-01-01' GROUP BY serie_id, ano_referencia) u
      ON u.serie_id = b.serie_id AND u.ano_referencia = b.ano_referencia AND u.data = b.data
),
fim AS (
    SELECT b.serie_id, CAST(b.ano_referencia AS INTEGER) AS ano, b.data, b.mediana
    FROM base b
    JOIN (SELECT serie_id, ano_referencia, MAX(data) AS data FROM base
          WHERE data <= ano_referencia || '-12-31' GROUP BY serie_id, ano_referencia) u
      ON u.serie_id = b.serie_id AND u.ano_referencia = b.ano_referencia AND u.data = b.data
),
anos AS (
    SELECT DISTINCT serie_id, CAST(ano_referencia AS INTEGER) AS ano FROM base
    WHERE CAST(ano_referencia AS INTEGER) <= (SELECT CAST(substr(MAX(data), 1, 4) AS INTEGER) FROM base)
)
SELECT a.serie_id, a.ano,
       i.data AS data_inicio, i.mediana AS esperado_inicio,
       f.data AS data_fim, f.mediana AS esperado_fim,
       r.valor AS realizado,
       r.valor - i.mediana AS erro_inicio,
       r.valor - f.mediana AS erro_fim
FROM anos a
LEFT JOIN inicio i ON i.serie_id = a.serie_id AND i.ano = a.ano
LEFT JOIN fim f ON f.serie_id = a.serie_id AND f.ano = a.ano
LEFT JOIN v_realizado_anual r ON r.serie_id = a.serie_id AND r.ano = a.ano;

-- O que o mercado espera hoje: medianas do último Focus (base 0) para cada ano de referência.
CREATE VIEW v_focus_atual AS
SELECT f.serie_id, CAST(f.ano_referencia AS INTEGER) AS ano, f.data, f.mediana
FROM focus f
JOIN (SELECT serie_id, MAX(data) AS data FROM focus WHERE base_calculo = '0' GROUP BY serie_id) u
  ON u.serie_id = f.serie_id AND u.data = f.data
WHERE f.base_calculo = '0';
-- fim do esquema
