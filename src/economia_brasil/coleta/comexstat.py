"""Cliente do Comex Stat (MDIC): exportações e importações mensais do Brasil, em US$ FOB."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from economia_brasil.coleta.http import ErroColeta, enviar_json

URL = "https://api-comexstat.mdic.gov.br/general"
COLUNAS = ("data", "exportacao", "importacao", "saldo")
JANELA_MESES = 60
FLUXOS = ("export", "import")


def janelas(inicio: date, fim: date, meses: int = JANELA_MESES) -> list[tuple[date, date]]:
    """Divide [inicio, fim] em janelas mensais contíguas de até `meses` meses (sempre no dia 1)."""
    resultado = []
    atual = date(inicio.year, inicio.month, 1)
    limite_final = date(fim.year, fim.month, 1)
    while atual <= limite_final:
        indice = atual.year * 12 + atual.month - 1 + meses - 1
        ultimo = min(date(indice // 12, indice % 12 + 1, 1), limite_final)
        resultado.append((atual, ultimo))
        indice_prox = ultimo.year * 12 + ultimo.month
        atual = date(indice_prox // 12, indice_prox % 12 + 1, 1)
    return resultado


def _corpo(fluxo: str, de: date, ate: date) -> dict[str, Any]:
    return {
        "flow": fluxo,
        "monthDetail": True,
        "period": {"from": f"{de:%Y-%m}", "to": f"{ate:%Y-%m}"},
        "filters": [],
        "details": [],
        "metrics": ["metricFOB"],
    }


def _valores(resposta: Any) -> dict[date, int]:
    if not isinstance(resposta, dict) or resposta.get("success") is not True:
        raise ErroColeta(f"resposta do Comex Stat sem sucesso: {str(resposta)[:160]}")
    lista = (resposta.get("data") or {}).get("list")
    if not isinstance(lista, list):
        raise ErroColeta(f"resposta do Comex Stat sem data.list: {str(resposta)[:160]}")
    valores: dict[date, int] = {}
    for linha in lista:
        try:
            mes = date(int(linha["year"]), int(linha["monthNumber"]), 1)
            valores[mes] = int(linha["metricFOB"])
        except (KeyError, TypeError, ValueError) as e:
            raise ErroColeta(f"linha do Comex Stat fora do formato esperado: {linha!r}") from e
    return valores


def buscar(inicio: date, fim: date, *, enviar: Callable[[str, Any], Any] = enviar_json) -> list[dict[str, str]]:
    """Exportação, importação e saldo (US$ FOB) por mês. Falha se algum mês tiver só um dos fluxos."""
    exportacao: dict[date, int] = {}
    importacao: dict[date, int] = {}
    for de, ate in janelas(inicio, fim):
        exportacao.update(_valores(enviar(URL, _corpo("export", de, ate))))
        importacao.update(_valores(enviar(URL, _corpo("import", de, ate))))
    if set(exportacao) != set(importacao):
        diferentes = sorted(set(exportacao) ^ set(importacao))
        raise ErroColeta(f"meses com apenas um dos fluxos no Comex Stat: {[d.isoformat() for d in diferentes[:5]]}")
    return [
        {
            "data": mes.isoformat(),
            "exportacao": str(exportacao[mes]),
            "importacao": str(importacao[mes]),
            "saldo": str(exportacao[mes] - importacao[mes]),
        }
        for mes in sorted(exportacao)
    ]


def ultimo(*, enviar: Callable[[str, Any], Any] = enviar_json, hoje: date | None = None) -> dict[str, str]:
    """Último mês disponível (busca os 14 meses mais recentes); `valor` é o saldo."""
    hoje = hoje or date.today()
    indice = hoje.year * 12 + hoje.month - 1 - 13
    inicio = date(indice // 12, indice % 12 + 1, 1)
    linhas = buscar(inicio, hoje, enviar=enviar)
    if not linhas:
        raise ErroColeta("Comex Stat sem dados nos últimos 14 meses")
    ultima = linhas[-1]
    return {**ultima, "valor": ultima["saldo"]}
