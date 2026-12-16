"""Cliente do SGS (Sistema Gerenciador de Séries Temporais) do Banco Central."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from economia_brasil.coleta.http import ErroColeta, ErroNaoEncontrado, obter_json

URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
# O SGS limita a janela de consulta de séries diárias; 10 anos é o teto usado aqui por segurança.
JANELA_ANOS = 10
COLUNAS = ("data", "valor")
JANELA_ULTIMO_DIAS = 540


def janelas(inicio: date, fim: date, anos: int = JANELA_ANOS) -> list[tuple[date, date]]:
    """Divide [inicio, fim] em janelas contíguas de até `anos` anos, sem sobreposição."""
    resultado = []
    atual = inicio
    while atual <= fim:
        try:
            proximo = atual.replace(year=atual.year + anos)
        except ValueError:  # 29 de fevereiro
            proximo = atual.replace(year=atual.year + anos, day=28)
        limite = min(proximo - timedelta(days=1), fim)
        resultado.append((atual, limite))
        atual = limite + timedelta(days=1)
    return resultado


def _converter(linha: Any) -> dict[str, str] | None:
    if not isinstance(linha, dict) or "data" not in linha or "valor" not in linha:
        raise ErroColeta(f"linha fora do formato esperado do SGS: {linha!r}")
    if linha["valor"] in (None, ""):
        return None
    try:
        float(linha["valor"])
        dia = datetime.strptime(linha["data"], "%d/%m/%Y").date()
    except (TypeError, ValueError) as e:
        raise ErroColeta(f"valor ou data inválidos no SGS: {linha!r}") from e
    return {"data": dia.isoformat(), "valor": str(linha["valor"])}


def buscar(codigo: str, inicio: date, fim: date, *, obter: Callable[[str], Any] = obter_json) -> list[dict[str, str]]:
    """Série completa entre `inicio` e `fim`, ordenada por data e sem duplicatas."""
    por_data: dict[str, dict[str, str]] = {}
    for ini, fi in janelas(inicio, fim):
        url = f"{URL.format(codigo=codigo)}?formato=json&dataInicial={ini:%d/%m/%Y}&dataFinal={fi:%d/%m/%Y}"
        try:
            dados = obter(url)
        except ErroNaoEncontrado:
            continue  # o SGS responde 404 para janela anterior ao início da série
        if not isinstance(dados, list):
            raise ErroColeta(f"resposta do SGS {codigo} não é uma lista: {str(dados)[:120]}")
        for linha in dados:
            convertida = _converter(linha)
            if convertida:
                por_data[convertida["data"]] = convertida
    if not por_data:
        raise ErroColeta(f"SGS {codigo}: nenhuma janela devolveu dados (confira o código)")
    return [por_data[d] for d in sorted(por_data)]


def ultimo(codigo: str, *, obter: Callable[[str], Any] = obter_json, hoje: date | None = None) -> dict[str, str]:
    """Último ponto da série, buscado numa janela recente (o endpoint /ultimos/N do SGS devolve 503)."""
    hoje = hoje or date.today()
    return buscar(codigo, hoje - timedelta(days=JANELA_ULTIMO_DIAS), hoje, obter=obter)[-1]
