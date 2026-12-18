"""Leitura do banco SQLite em tabelas do pandas, prontas para os gráficos."""

from __future__ import annotations

import sqlite3

import pandas as pd

from economia_brasil import banco


def _tabela(con: sqlite3.Connection, sql: str, params: dict | tuple = ()) -> pd.DataFrame:
    df = pd.read_sql_query(sql, con, params=params)
    df["data"] = pd.to_datetime(df["data"])
    return df


def serie(con: sqlite3.Connection, serie_id: str) -> pd.DataFrame:
    """Série de um valor por data (SGS e Serasa): colunas `data` e `valor`."""
    return _tabela(con, "SELECT data, valor FROM valores WHERE serie_id = ? ORDER BY data", (serie_id,))


def pib(con: sqlite3.Connection) -> pd.DataFrame:
    """PIB trimestral, uma linha por trimestre e uma coluna por variável do IBGE (6561, 6562 e 6564)."""
    longa = _tabela(con, "SELECT data, variavel, valor FROM pib WHERE serie_id = 'pib_trimestral' ORDER BY data")
    larga = longa.pivot(index="data", columns="variavel", values="valor").reset_index()
    return larga.rename(
        columns={
            "6561": "contra_mesmo_trimestre",
            "6562": "acumulado_4_trimestres",
            "6564": "contra_trimestre_anterior",
        }
    )


def balanca(con: sqlite3.Connection) -> pd.DataFrame:
    """Balança comercial mensal em US$ bilhões, com o saldo acumulado em 12 meses."""
    df = _tabela(con, "SELECT data, exportacao, importacao, saldo FROM balanca ORDER BY data")
    for coluna in ("exportacao", "importacao", "saldo"):
        df[coluna] = df[coluna] / 1e9
    df["saldo_12m"] = df["saldo"].rolling(12).sum()
    return df


def trajetoria_focus(con: sqlite3.Connection, serie_id: str, ano: int) -> pd.DataFrame:
    """Mediana diária do Focus (base 0) para o ano de referência: como a expectativa mudou ao longo do tempo."""
    return _tabela(
        con,
        "SELECT data, mediana FROM focus"
        " WHERE serie_id = ? AND ano_referencia = ? AND base_calculo = '0' ORDER BY data",
        (serie_id, str(ano)),
    )


def expectativa_realizado(con: sqlite3.Connection, serie_id: str) -> pd.DataFrame:
    """Linhas de `v_expectativa_realizado` de um indicador do Focus, uma por ano."""
    return pd.read_sql_query(banco.consulta("expectativa_realizado"), con, params={"serie_id": serie_id})
