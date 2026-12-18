"""Métricas: variações, conferências e expectativa x realizado.

Os cálculos ficam aqui e em `sql/`; o dashboard só exibe o resultado.
"""

from __future__ import annotations

import sqlite3
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date

from economia_brasil import banco


def variacao_pct(atual: float, base: float) -> float | None:
    """Variação percentual de `base` para `atual`; None se a base for zero."""
    return None if base == 0 else (atual / base - 1) * 100


def composto_12m(mensais: list[float]) -> float:
    """Acumula 12 variações mensais (em %) por juros compostos e devolve a variação em %."""
    if len(mensais) != 12:
        raise ValueError(f"preciso de 12 variações mensais, recebi {len(mensais)}")
    produto = 1.0
    for v in mensais:
        produto *= 1 + v / 100
    return (produto - 1) * 100


@dataclass(frozen=True)
class Divergencia:
    data: str
    composto: float
    publicado: float

    @property
    def diferenca(self) -> float:
        return self.composto - self.publicado


def conferir_ipca(con: sqlite3.Connection, tolerancia: float = 0.05) -> tuple[int, list[Divergencia]]:
    """Compara o IPCA em 12 meses publicado (SGS 13522) com o composto dos 12 IPCAs mensais (SGS 433).

    Devolve quantos meses foram comparados e os que diferem mais que `tolerancia` ponto percentual (a conta
    com variações mensais arredondadas não bate exatamente com o índice do IBGE)."""
    mensais = con.execute("SELECT data, valor FROM valores WHERE serie_id = 'ipca_mensal' ORDER BY data").fetchall()
    publicado = dict(con.execute("SELECT data, valor FROM valores WHERE serie_id = 'ipca_12m'"))
    divergencias, comparados = [], 0
    for i in range(11, len(mensais)):
        data = mensais[i][0]
        if data not in publicado:
            continue
        comparados += 1
        d = Divergencia(data, composto_12m([v for _, v in mensais[i - 11 : i + 1]]), publicado[data])
        if abs(d.diferenca) > tolerancia:
            divergencias.append(d)
    return comparados, divergencias


@dataclass(frozen=True)
class LinhaFocus:
    serie_id: str
    ano: int
    data_inicio: str | None
    esperado_inicio: float | None
    data_fim: str | None
    esperado_fim: float | None
    realizado: float | None
    erro_inicio: float | None
    erro_fim: float | None


def expectativa_realizado(con: sqlite3.Connection, serie_id: str | None = None) -> list[LinhaFocus]:
    """Linhas da view `v_expectativa_realizado`, filtradas por indicador do Focus (ex.: 'focus_ipca')."""
    return [
        LinhaFocus(*linha) for linha in con.execute(banco.consulta("expectativa_realizado"), {"serie_id": serie_id})
    ]


@dataclass(frozen=True)
class Resumo:
    serie_id: str
    data: str
    valor: float
    anterior_data: str | None
    anterior_valor: float | None
    ano_anterior_data: str | None
    ano_anterior_valor: float | None

    @property
    def variacao_vs_anterior(self) -> float | None:
        return None if self.anterior_valor is None else self.valor - self.anterior_valor

    @property
    def variacao_vs_ano_anterior(self) -> float | None:
        return None if self.ano_anterior_valor is None else self.valor - self.ano_anterior_valor


def resumo(con: sqlite3.Connection, serie_id: str) -> Resumo | None:
    """Último valor de uma série de `valores`, o valor anterior e o de um ano antes (último dado até a mesma data)."""
    linhas = con.execute("SELECT data, valor FROM valores WHERE serie_id = ? ORDER BY data", (serie_id,)).fetchall()
    if not linhas:
        return None
    datas = [d for d, _ in linhas]
    data, valor = linhas[-1]
    ano_antes = date.fromisoformat(data)
    try:
        ano_antes = ano_antes.replace(year=ano_antes.year - 1)
    except ValueError:  # 29 de fevereiro
        ano_antes = ano_antes.replace(year=ano_antes.year - 1, day=28)
    i = bisect_right(datas, ano_antes.isoformat()) - 1
    anterior = linhas[-2] if len(linhas) > 1 else (None, None)
    antigo = linhas[i] if i >= 0 else (None, None)
    return Resumo(serie_id, data, valor, anterior[0], anterior[1], antigo[0], antigo[1])


@dataclass(frozen=True)
class ResumoPib:
    data: str
    contra_trimestre_anterior: float | None
    contra_mesmo_trimestre_ano_anterior: float | None
    acumulado_4_trimestres: float | None


def resumo_pib(con: sqlite3.Connection) -> ResumoPib | None:
    """Último trimestre do PIB com as três variações do IBGE (SIDRA 6564, 6561 e 6562)."""
    linha = con.execute("SELECT MAX(data) FROM pib WHERE serie_id = 'pib_trimestral'").fetchone()
    if linha[0] is None:
        return None
    valores = dict(
        con.execute("SELECT variavel, valor FROM pib WHERE serie_id = 'pib_trimestral' AND data = ?", (linha[0],))
    )
    return ResumoPib(linha[0], valores.get("6564"), valores.get("6561"), valores.get("6562"))


@dataclass(frozen=True)
class ResumoBalanca:
    data: str
    exportacao: int
    importacao: int
    saldo: int
    saldo_12m: int | None
    saldo_12m_ano_anterior: int | None


def resumo_balanca(con: sqlite3.Connection) -> ResumoBalanca | None:
    """Último mês da balança comercial, com o saldo acumulado em 12 meses e o do período de 12 meses anterior."""
    linhas = con.execute(
        "SELECT data, exportacao, importacao, saldo FROM balanca WHERE serie_id = 'balanca_saldo' ORDER BY data"
    ).fetchall()
    if not linhas:
        return None
    saldos = [x[3] for x in linhas]
    ultimo = linhas[-1]
    acum = sum(saldos[-12:]) if len(saldos) >= 12 else None
    acum_antes = sum(saldos[-24:-12]) if len(saldos) >= 24 else None
    return ResumoBalanca(ultimo[0], ultimo[1], ultimo[2], ultimo[3], acum, acum_antes)


@dataclass(frozen=True)
class ProjecaoAtual:
    serie_id: str
    ano: int
    data: str
    mediana: float


def focus_atual(con: sqlite3.Connection, a_partir_de: int | None = None) -> list[ProjecaoAtual]:
    """Medianas do Focus mais recente por indicador e ano de referência (opcionalmente desde um ano)."""
    linhas = con.execute("SELECT serie_id, ano, data, mediana FROM v_focus_atual ORDER BY serie_id, ano")
    return [ProjecaoAtual(*x) for x in linhas if a_partir_de is None or x[1] >= a_partir_de]
