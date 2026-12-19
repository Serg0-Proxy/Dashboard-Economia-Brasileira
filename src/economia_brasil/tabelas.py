"""Tabelas e CSVs dos blocos do dashboard, já formatados em Python."""

from __future__ import annotations

import pandas as pd

from economia_brasil import formato

LINHAS_VISIVEIS = 60


def juntar(series: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Une séries de uma coluna `valor` pela data (união das datas), uma coluna por série."""
    resultado = None
    for nome, df in series.items():
        parte = df.rename(columns={"valor": nome})[["data", nome]]
        resultado = parte if resultado is None else resultado.merge(parte, on="data", how="outer")
    return resultado.sort_values("data").reset_index(drop=True)


def _data(valor, tipo: str) -> str:
    if tipo == "ano":
        return str(int(valor))
    d = pd.Timestamp(valor)
    if tipo == "dia":
        return f"{d.day:02d}/{d.month:02d}/{d.year}"
    if tipo == "trimestre":
        return f"{(d.month - 1) // 3 + 1}º tri {d.year}"
    return f"{d.month:02d}/{d.year}"


def _numero(valor, casas: int) -> str:
    return "-" if pd.isna(valor) else formato.numero(float(valor), casas)


def dado_ate(df: pd.DataFrame, tipo: str) -> str:
    """Última data da tabela, em português ('novembro de 2026', '11/12/2026')."""
    ultimo = pd.Timestamp(df["data"].max())
    return formato.data_br(ultimo.date().isoformat()) if tipo == "dia" else formato.mes_ano(ultimo.date().isoformat())


def formatar(df: pd.DataFrame, casas: dict[str, int], tipo_data: str, coluna_data: str = "data") -> dict:
    """Tabela para exibição: colunas legíveis, as últimas linhas (mais recentes primeiro) e o total de registros."""
    recorte = df.tail(LINHAS_VISIVEIS).iloc[::-1]
    linhas = [
        [_data(r[coluna_data], tipo_data), *[_numero(r[c], n) for c, n in casas.items()]] for _, r in recorte.iterrows()
    ]
    return {"colunas": ["Período", *casas], "linhas": linhas, "total": int(len(df))}


def csv(df: pd.DataFrame) -> str:
    """Série completa em CSV (datas ISO, ponto decimal), para baixar."""
    return df.to_csv(index=False, date_format="%Y-%m-%d", lineterminator="\n")
