"""Formatação de números e datas em português do Brasil (decimal com vírgula, milhar com ponto)."""

from __future__ import annotations

from datetime import date

MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)  # fmt: skip
MENOS = "\u2212"


def numero(valor: float, casas: int = 2, sinal: bool = False) -> str:
    """12345.678 -> '12.345,68'. Com `sinal=True`, mostra '+' nos positivos; negativos usam o sinal de menos."""
    texto = f"{abs(valor):,.{casas}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")
    if valor < 0 and float(texto.replace(".", "").replace(",", ".")) != 0:
        return MENOS + texto
    return ("+" + texto) if sinal and float(texto.replace(".", "").replace(",", ".")) != 0 else texto


def percentual(valor: float, casas: int = 2) -> str:
    return f"{numero(valor, casas)}%"


def pontos(valor: float, casas: int = 2) -> str:
    """Diferença em pontos percentuais, com sinal: '+0,19 p.p.'."""
    return f"{numero(valor, casas, sinal=True)} p.p."


def abreviado(valor: float, casas: int = 2) -> str:
    """9477316 -> '9,48 milhões'; 820292 -> '820,3 mil'."""
    magnitude = abs(valor)
    if magnitude >= 1_000_000:
        return f"{numero(valor / 1_000_000, casas)} milhões"
    if magnitude >= 1_000:
        return f"{numero(valor / 1_000, 1)} mil"
    return numero(valor, 0)


def _data(iso: str) -> date:
    return date.fromisoformat(iso[:10])


def mes_ano(iso: str) -> str:
    """'2026-11-01' -> 'novembro de 2026'."""
    d = _data(iso)
    return f"{MESES[d.month - 1]} de {d.year}"


def mes_abreviado(iso: str) -> str:
    """'2026-11-01' -> 'nov/2026'."""
    d = _data(iso)
    return f"{MESES[d.month - 1][:3]}/{d.year}"


def data_br(iso: str) -> str:
    """'2026-12-11' -> '11/12/2026'."""
    d = _data(iso)
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def trimestre(iso: str) -> str:
    """'2026-07-01' -> '3º trimestre de 2026'."""
    d = _data(iso)
    return f"{(d.month - 1) // 3 + 1}º trimestre de {d.year}"


def posicao(valor: float, referencia: float, casas: int = 2) -> str:
    """'acima de', 'abaixo de' ou 'igual a' (comparando valores arredondados como são exibidos)."""
    a, b = round(valor, casas), round(referencia, casas)
    return "acima de" if a > b else "abaixo de" if a < b else "igual a"
