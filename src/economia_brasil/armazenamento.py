"""Leitura e validação dos CSVs de série (`data/series/` e `data/manual/`)."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from economia_brasil import catalogo, config
from economia_brasil.coleta import comexstat, olinda, sgs, sidra

CHAVES = {
    "sgs": ("data",),
    "sidra": ("data", "variavel"),
    "olinda": ("data", "ano_referencia", "base_calculo"),
    "comexstat": ("data",),
}
COLUNA_PRINCIPAL = {"sgs": "valor", "sidra": "valor", "olinda": "mediana", "comexstat": "saldo", "serasa": "valor"}
# Limites de sanidade (pegam erro grosseiro, como valor trocado de coluna; não são critério estatístico).
LIMITES = {
    "% a.m.": (-50.0, 100.0),
    "% a.a.": (-100.0, 1000.0),
    "%": (-100.0, 1000.0),
    "% do PIB": (0.0, 300.0),
    "R$/US$": (0.0, 100.0),
    "CNPJs": (0.0, 1e9),
    "processos": (0.0, 1e9),
}
TOLERANCIA_DIAS = {"diaria": 15, "semanal": 30, "mensal": 180, "trimestral": 240, "anual": 500}
PASSO_MESES = {"mensal": 1, "trimestral": 3}


@dataclass
class Relatorio:
    erros: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def caminho(serie: catalogo.Serie, raiz: Path | None = None) -> Path:
    raiz = config.raiz_do_projeto(raiz)
    pasta = "manual" if serie.coleta == "semimanual" else "series"
    return raiz / "data" / pasta / f"{serie.id}.csv"


def colunas_esperadas(serie: catalogo.Serie) -> tuple[str, ...]:
    if serie.coleta == "semimanual":
        return ("data", "valor")
    return {"sgs": sgs.COLUNAS, "sidra": sidra.COLUNAS, "olinda": olinda.COLUNAS, "comexstat": comexstat.COLUNAS}[
        serie.sistema
    ]


def ler(serie: catalogo.Serie, raiz: Path | None = None) -> list[dict[str, str]]:
    raiz = config.raiz_do_projeto(raiz)
    with caminho(serie, raiz).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _chave(serie: catalogo.Serie) -> tuple[str, ...]:
    return ("data",) if serie.coleta == "semimanual" else CHAVES[serie.sistema]


def _numero(texto: str) -> float | None:
    try:
        return float(texto)
    except ValueError:
        return None


def _proximo_mes(d: date, passo: int) -> date:
    indice = d.year * 12 + d.month - 1 + passo
    return date(indice // 12, indice % 12 + 1, 1)


def _validar_serie(s: catalogo.Serie, raiz: Path, hoje: date, rel: Relatorio) -> None:
    arquivo = caminho(s, raiz)
    if not arquivo.exists():
        origem = "economia importar-serasa" if s.coleta == "semimanual" else "economia coletar"
        rel.erros.append(f"{s.id}: arquivo ausente ({arquivo.relative_to(raiz)}); rode `{origem}`")
        return
    if arquivo.stat().st_size == 0:
        origem = "economia importar-serasa" if s.coleta == "semimanual" else "economia coletar"
        rel.erros.append(f"{s.id}: arquivo vazio (0 bytes); rode `{origem}`")
        return
    with arquivo.open(encoding="utf-8", newline="") as f:
        leitor = csv.DictReader(f)
        if tuple(leitor.fieldnames or ()) != colunas_esperadas(s):
            rel.erros.append(f"{s.id}: colunas {leitor.fieldnames} diferentes de {list(colunas_esperadas(s))}")
            return
        linhas = list(leitor)
    if not linhas:
        rel.erros.append(f"{s.id}: arquivo sem linhas")
        return

    principal = COLUNA_PRINCIPAL[s.sistema]
    limites = LIMITES.get(s.unidade)
    vistas: set[tuple[str, ...]] = set()
    anterior = ""
    datas: set[date] = set()
    problemas = 0
    for n, linha in enumerate(linhas, start=2):
        try:
            dia = date.fromisoformat(linha["data"])
        except ValueError:
            rel.erros.append(f"{s.id} linha {n}: data inválida {linha['data']!r}")
            problemas += 1
            continue
        datas.add(dia)
        if linha["data"] < anterior:
            rel.erros.append(f"{s.id} linha {n}: data fora de ordem ({linha['data']} depois de {anterior})")
            problemas += 1
        anterior = linha["data"]
        chave = tuple(linha[c] for c in _chave(s))
        if chave in vistas:
            rel.erros.append(f"{s.id} linha {n}: linha duplicada para {dict(zip(_chave(s), chave, strict=True))}")
            problemas += 1
        vistas.add(chave)
        valor = _numero(linha[principal])
        if valor is None:
            rel.erros.append(f"{s.id} linha {n}: {principal} não numérico ({linha[principal]!r})")
            problemas += 1
        elif limites and not limites[0] <= valor <= limites[1]:
            rel.erros.append(
                f"{s.id} linha {n}: {principal}={valor} fora do intervalo plausível {limites} ({s.unidade})"
            )
            problemas += 1
        if problemas >= 5:
            rel.erros.append(f"{s.id}: muitos problemas, parei de listar")
            return

    ultima = max(datas)
    defasagem = (hoje - ultima).days
    if defasagem > TOLERANCIA_DIAS[s.frequencia]:
        rel.avisos.append(
            f"{s.id}: último dado em {ultima} ({defasagem} dias atrás; tolerância de {TOLERANCIA_DIAS[s.frequencia]})"
        )
    passo = PASSO_MESES.get(s.frequencia)
    if passo and s.sistema != "olinda":
        esperados, atual = [], min(datas)
        while atual <= ultima:
            esperados.append(atual)
            atual = _proximo_mes(atual, passo)
        faltando = [d.isoformat() for d in esperados if d not in datas]
        if faltando:
            rel.avisos.append(f"{s.id}: {len(faltando)} período(s) ausente(s), por exemplo {faltando[:3]}")


def validar(
    series: list[catalogo.Serie] | None = None,
    *,
    raiz: Path | None = None,
    hoje: date | None = None,
) -> Relatorio:
    raiz = config.raiz_do_projeto(raiz)
    series = series if series is not None else catalogo.carregar()
    hoje = hoje or date.today()
    rel = Relatorio()
    for s in series:
        _validar_serie(s, raiz, hoje, rel)
    return rel


def nome_seguro(texto: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", texto.lower())
