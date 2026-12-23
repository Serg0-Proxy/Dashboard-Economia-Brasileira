"""Cliente da API SIDRA do IBGE (tabelas com uma classificação, nível territorial Brasil)."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date
from typing import Any

from economia_brasil.coleta.http import ErroColeta, obter_json

URL = "https://servicodados.ibge.gov.br/api/v3/agregados"
COLUNAS = ("data", "variavel", "valor")
# formato do campo `codigo` no catálogo: tabela:variavel+variavel:classificacao=categoria
PADRAO_CODIGO = re.compile(r"(\d+):(\d+(?:\+\d+)*):(\d+)=(\d+)")


def interpretar_codigo(codigo: str) -> tuple[str, list[str], str, str]:
    """Ex.: '5932:6561+6564:11255=90707' -> ('5932', ['6561', '6564'], '11255', '90707')."""
    m = PADRAO_CODIGO.fullmatch(codigo)
    if not m:
        raise ErroColeta(f"código SIDRA fora do formato tabela:variaveis:classificacao=categoria: {codigo!r}")
    return m[1], m[2].split("+"), m[3], m[4]


def _url(codigo: str, periodo: str) -> str:
    tabela, variaveis, classe, categoria = interpretar_codigo(codigo)
    periodo = "-1" if periodo == "last" else periodo
    return (
        f"{URL}/{tabela}/periodos/{periodo}/variaveis/{'|'.join(variaveis)}"
        f"?localidades=N1[all]&classificacao={classe}[{categoria}]&view=flat"
    )


def _data_do_trimestre(codigo: str) -> date:
    m = re.fullmatch(r"(\d{4})0([1-4])", codigo)
    if not m:
        raise ErroColeta(f"código de trimestre inesperado no SIDRA: {codigo!r}")
    return date(int(m[1]), 3 * (int(m[2]) - 1) + 1, 1)


def _converter(dados: Any) -> list[dict[str, str]]:
    if not isinstance(dados, list) or len(dados) < 2 or not isinstance(dados[0], dict):
        raise ErroColeta(f"resposta do SIDRA sem cabeçalho e dados: {str(dados)[:120]}")
    cabecalho = dados[0]
    chave_periodo = next(
        (k for k, v in cabecalho.items() if str(v).startswith("Trimestre") and "(Código)" in str(v)), None
    )
    chave_variavel = next((k for k, v in cabecalho.items() if str(v) == "Variável (Código)"), None)
    if not chave_periodo or not chave_variavel:
        raise ErroColeta(f"cabeçalho do SIDRA inesperado: {cabecalho}")
    linhas = []
    for linha in dados[1:]:
        try:
            valor = float(linha["V"])
        except (KeyError, TypeError, ValueError):
            continue  # "-", "..." e "X" indicam dado ausente
        if chave_periodo not in linha or chave_variavel not in linha:
            raise ErroColeta(f"linha do SIDRA sem período ou variável: {linha!r}")
        linhas.append(
            {
                "data": _data_do_trimestre(str(linha[chave_periodo])).isoformat(),
                "variavel": str(linha[chave_variavel]),
                "valor": str(valor),
            }
        )
    return sorted(linhas, key=lambda x: (x["data"], x["variavel"]))


def buscar(codigo: str, inicio: date, *, obter: Callable[[str], Any] = obter_json) -> list[dict[str, str]]:
    """Todos os trimestres desde `inicio`, uma linha por trimestre e variável."""
    return [x for x in _converter(obter(_url(codigo, "all"))) if x["data"] >= inicio.isoformat()]


def ultimo(codigo: str, *, obter: Callable[[str], Any] = obter_json) -> dict[str, str]:
    """Último trimestre divulgado (última variável da lista, por código)."""
    linhas = _converter(obter(_url(codigo, "last")))
    if not linhas:
        raise ErroColeta(f"SIDRA {codigo} sem dados")
    return linhas[-1]
