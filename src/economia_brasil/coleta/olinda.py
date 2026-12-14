"""Cliente do Olinda (API OData do Banco Central) para as expectativas do Boletim Focus."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any
from urllib.parse import quote

from economia_brasil.coleta.http import ErroColeta, obter_json

BASE = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
TAMANHO_PAGINA = 10000
# nome na API -> nome na coluna do CSV
CAMPOS = {
    "Data": "data",
    "DataReferencia": "ano_referencia",
    "Mediana": "mediana",
    "Media": "media",
    "DesvioPadrao": "desvio_padrao",
    "Minimo": "minimo",
    "Maximo": "maximo",
    "numeroRespondentes": "respondentes",
    "baseCalculo": "base_calculo",
}
COLUNAS = tuple(CAMPOS.values())
OBRIGATORIOS = ("Data", "DataReferencia", "Mediana")


def _url(endpoint: str, indicador: str, inicio: date, pular: int, topo: int, ordem: str = "Data") -> str:
    filtro = f"Indicador eq '{indicador}' and Data ge '{inicio.isoformat()}'"
    consulta = {"$filter": filtro, "$orderby": ordem, "$format": "json", "$top": topo, "$skip": pular}
    partes = "&".join(f"{k}={quote(str(v), safe='')}" for k, v in consulta.items())
    return f"{BASE}{endpoint}?{partes}"


def _converter(linha: Any) -> dict[str, str]:
    if not isinstance(linha, dict):
        raise ErroColeta(f"linha fora do formato esperado do Olinda: {linha!r}")
    faltando = [c for c in OBRIGATORIOS if c not in linha]
    if faltando:
        raise ErroColeta(f"campos do Focus ausentes na resposta: {faltando}; recebidos: {sorted(linha)}")
    return {novo: "" if linha.get(velho) is None else str(linha[velho]) for velho, novo in CAMPOS.items()}


def buscar(
    endpoint: str,
    indicador: str,
    inicio: date,
    *,
    obter: Callable[[str], Any] = obter_json,
    topo: int = TAMANHO_PAGINA,
) -> list[dict[str, str]]:
    """Todas as expectativas de um indicador desde `inicio`, paginando com $top e $skip."""
    linhas: list[dict[str, str]] = []
    pular = 0
    while True:
        dados = obter(_url(endpoint, indicador, inicio, pular, topo))
        if not isinstance(dados, dict) or not isinstance(dados.get("value"), list):
            raise ErroColeta(f"resposta do Olinda sem a lista 'value': {str(dados)[:120]}")
        pagina = dados["value"]
        linhas.extend(_converter(x) for x in pagina)
        if len(pagina) < topo:
            return linhas
        pular += topo


def ultimo(endpoint: str, indicador: str, *, obter: Callable[[str], Any] = obter_json) -> dict[str, str]:
    """Registro mais recente do indicador (usado para conferir se o nome existe)."""
    dados = obter(_url(endpoint, indicador, date(2000, 1, 1), 0, 1, ordem="Data desc"))
    if not isinstance(dados, dict) or not dados.get("value"):
        raise ErroColeta(f"Olinda {endpoint}/{indicador} sem dados")
    return _converter(dados["value"][0])
