"""Gera CSVs sintéticos (inventados, só para testes) para as 19 séries do catálogo."""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

FOCO = (
    "data",
    "ano_referencia",
    "mediana",
    "media",
    "desvio_padrao",
    "minimo",
    "maximo",
    "respondentes",
    "base_calculo",
)


def _meses(inicio: tuple[int, int], fim: tuple[int, int]) -> list[date]:
    ano, mes = inicio
    saida = []
    while (ano, mes) <= fim:
        saida.append(date(ano, mes, 1))
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return saida


def _escrever(raiz: Path, pasta: str, id_: str, colunas, linhas) -> None:
    destino = raiz / "data" / pasta / f"{id_}.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    corpo = "".join(",".join(map(str, linha)) + "\n" for linha in linhas)
    destino.write_text(",".join(colunas) + "\n" + corpo, encoding="utf-8")


def _onda(i: int, base: float, amplitude: float) -> float:
    return round(base + amplitude * math.sin(i / 5), 2)


def _mensal(raiz: Path, id_: str, inicio, fim, base: float, amplitude: float, pasta: str = "series") -> None:
    meses = _meses(inicio, fim)
    _escrever(
        raiz, pasta, id_, ("data", "valor"), [(m.isoformat(), _onda(i, base, amplitude)) for i, m in enumerate(meses)]
    )


def _diaria(raiz: Path, id_: str, base: float, amplitude: float) -> None:
    datas = [m for m in _meses((2021, 1), (2026, 12))]
    extras = [date(a, 12, 30) for a in range(2021, 2026)] + [date(2026, 12, 15)]
    todas = sorted(set(datas) | set(extras))
    _escrever(
        raiz,
        "series",
        id_,
        ("data", "valor"),
        [(d.isoformat(), _onda(i, base, amplitude)) for i, d in enumerate(todas)],
    )


def gerar(raiz: Path) -> None:
    _mensal(raiz, "ipca_mensal", (2021, 1), (2026, 11), 0.4, 0.2)
    _mensal(raiz, "ipca_12m", (2021, 1), (2026, 11), 5.0, 1.0)
    _diaria(raiz, "selic_meta", 12.0, 2.0)
    _diaria(raiz, "cambio_ptax", 5.2, 0.4)
    _mensal(raiz, "desocupacao_pnadc", (2021, 1), (2026, 10), 6.5, 1.0)
    _mensal(raiz, "divida_bruta_pib", (2021, 1), (2026, 10), 80.0, 3.0)
    _mensal(raiz, "divida_liquida_pib", (2021, 1), (2026, 10), 65.0, 3.0)
    for id_, base in (("inadimplencia_total", 4.0), ("inadimplencia_pf", 5.0), ("inadimplencia_pj", 3.0)):
        _mensal(raiz, id_, (2021, 1), (2026, 10), base, 0.5)
    _mensal(raiz, "cnpjs_negativados", (2024, 1), (2026, 10), 8_000_000, 400_000, "manual")
    _mensal(raiz, "rj_processos", (2024, 1), (2026, 7), 70, 8, "manual")
    _mensal(raiz, "rj_cnpjs", (2024, 1), (2026, 7), 180, 20, "manual")
    trimestres = [date(a, m, 1) for a in range(2021, 2027) for m in (1, 4, 7, 10) if (a, m) <= (2026, 7)]
    linhas = []
    for i, t in enumerate(trimestres):
        linhas += [
            (t.isoformat(), 6561, _onda(i, 2.0, 1.0)),
            (t.isoformat(), 6562, _onda(i, 2.5, 0.8)),
            (t.isoformat(), 6564, _onda(i, 0.4, 0.5)),
        ]
    _escrever(raiz, "series", "pib_trimestral", ("data", "variavel", "valor"), linhas)
    meses = _meses((2021, 1), (2026, 11))
    linhas = [
        (m.isoformat(), 30_000_000_000 + i * 10_000_000, 25_000_000_000, 5_000_000_000 + i * 10_000_000)
        for i, m in enumerate(meses)
    ]
    _escrever(raiz, "series", "balanca_saldo", ("data", "exportacao", "importacao", "saldo"), linhas)
    for id_, base in (("focus_ipca", 4.5), ("focus_pib", 2.0), ("focus_selic", 11.0), ("focus_cambio", 5.2)):
        registros = []
        for ano in range(2021, 2028):
            datas = [date(ano - 1, 12, 20), date(ano, 1, 10), date(ano, 6, 10), date(ano, 12, 20)]
            for d in datas:
                if d > date(2026, 12, 11):
                    continue
                registros.append((d.isoformat(), ano, 0, round(base + (ano - 2021) * 0.1 + d.month * 0.01, 2)))
        registros.append(("2026-12-11", 2026, 0, base))
        registros.append(("2026-12-11", 2026, 1, base + 5))
        registros = sorted(set(registros))
        linhas = [(d, a, m, m, 0.1, "", "", 100, b) for d, a, b, m in registros]
        _escrever(raiz, "series", id_, FOCO, linhas)
