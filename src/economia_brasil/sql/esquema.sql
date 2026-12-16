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
