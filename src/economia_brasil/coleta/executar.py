"""Orquestra a coleta: escolhe as séries do catálogo, busca na fonte e grava os CSVs e o log."""

from __future__ import annotations

import csv
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from economia_brasil import catalogo, config
from economia_brasil.coleta import comexstat, olinda, sgs, sidra
from economia_brasil.coleta.http import ErroColeta, enviar_json, obter_json

SISTEMAS_IMPLEMENTADOS = ("sgs", "olinda", "sidra", "comexstat")
INICIO_PADRAO = date(2000, 1, 1)
PAUSA_ENTRE_SERIES = 1.0  # segundos; evita rajada de requisições à mesma fonte
COLUNAS_LOG = ("coletado_em", "serie_id", "linhas", "primeira_data", "ultima_data", "status", "mensagem")


@dataclass(frozen=True)
class Resultado:
    serie_id: str
    status: str  # "ok", "erro" ou "ignorada"
    linhas: int = 0
    mensagem: str = ""


def _inicio(serie: catalogo.Serie, pedido: date) -> date:
    """Começa no pedido, mas nunca antes do primeiro mês com dado da série (quando conhecido)."""
    if not serie.inicio:
        return pedido
    ano, mes = serie.inicio.split("-")
    return max(pedido, date(int(ano), int(mes), 1))


def _buscar(
    serie: catalogo.Serie, inicio: date, fim: date, obter: Callable[[str], Any], enviar: Callable[[str, Any], Any]
):
    if serie.sistema == "sgs":
        return sgs.COLUNAS, sgs.buscar(serie.codigo, inicio, fim, obter=obter)
    if serie.sistema == "sidra":
        return sidra.COLUNAS, sidra.buscar(serie.codigo, inicio, obter=obter)
    if serie.sistema == "comexstat":
        return comexstat.COLUNAS, comexstat.buscar(inicio, fim, enviar=enviar)
    endpoint, _, indicador = serie.codigo.partition(":")
    return olinda.COLUNAS, olinda.buscar(endpoint, indicador, inicio, obter=obter)


def escrever_csv(caminho: Path, colunas: tuple[str, ...], linhas: list[dict[str, str]]) -> None:
    """Grava em arquivo temporário e troca no final: uma falha nunca apaga o CSV anterior."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(".csv.tmp")
    with temporario.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=colunas, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(linhas)
    os.replace(temporario, caminho)


def _registrar(log: Path, r: Resultado, linhas: list[dict[str, str]]) -> None:
    novo = not log.exists()
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f, lineterminator="\n")
        if novo:
            escritor.writerow(COLUNAS_LOG)
        escritor.writerow(
            [
                datetime.now().astimezone().isoformat(timespec="seconds"),
                r.serie_id,
                r.linhas,
                linhas[0]["data"] if linhas else "",
                linhas[-1]["data"] if linhas else "",
                r.status,
                r.mensagem,
            ]
        )


def coletar(
    ids: list[str] | None = None,
    *,
    inicio: date = INICIO_PADRAO,
    fim: date | None = None,
    raiz: Path | None = None,
    series: list[catalogo.Serie] | None = None,
    obter: Callable[[str], Any] = obter_json,
    enviar: Callable[[str, Any], Any] = enviar_json,
) -> list[Resultado]:
    """Coleta as séries pedidas (ou todas as automáticas e implementadas) e grava `data/series/<id>.csv`."""
    raiz = config.raiz_do_projeto(raiz)
    series = series if series is not None else catalogo.carregar()
    fim = fim or date.today()
    por_id = {s.id: s for s in series}
    if ids:
        desconhecidas = [i for i in ids if i not in por_id]
        if desconhecidas:
            raise ValueError(f"séries fora do catálogo: {', '.join(desconhecidas)}")
        escolhidas = [por_id[i] for i in ids]
    else:
        escolhidas = [s for s in series if s.coleta == "api" and s.sistema in SISTEMAS_IMPLEMENTADOS]

    resultados = []
    primeira = True
    for s in escolhidas:
        linhas: list[dict[str, str]] = []
        if s.coleta != "api" or s.sistema not in SISTEMAS_IMPLEMENTADOS:
            motivo = "coleta semimanual" if s.coleta != "api" else f"cliente {s.sistema} ainda não implementado"
            resultados.append(Resultado(s.id, "ignorada", mensagem=motivo))
            continue
        if not primeira:
            time.sleep(PAUSA_ENTRE_SERIES)
        primeira = False
        try:
            colunas, linhas = _buscar(s, _inicio(s, inicio), fim, obter, enviar)
            if not linhas:
                raise ErroColeta("a fonte não devolveu nenhum dado")
            escrever_csv(raiz / "data" / "series" / f"{s.id}.csv", colunas, linhas)
            r = Resultado(s.id, "ok", len(linhas))
        except ErroColeta as e:
            r = Resultado(s.id, "erro", mensagem=str(e))
            linhas = []
        resultados.append(r)
        _registrar(raiz / "data" / "coleta_log.csv", r, linhas)
    return resultados


def verificar(
    *,
    series: list[catalogo.Serie] | None = None,
    obter: Callable[[str], Any] = obter_json,
    enviar: Callable[[str, Any], Any] = enviar_json,
) -> list[tuple[catalogo.Serie, str, dict[str, str] | None]]:
    """Consulta o ponto mais recente de cada série automática: confirma que o código existe e responde."""
    series = series if series is not None else catalogo.carregar()
    saida = []
    primeira = True
    for s in series:
        if s.coleta != "api" or s.sistema not in SISTEMAS_IMPLEMENTADOS:
            continue
        if not primeira:
            time.sleep(PAUSA_ENTRE_SERIES)
        primeira = False
        try:
            if s.sistema == "sgs":
                ponto = sgs.ultimo(s.codigo, obter=obter)
            elif s.sistema == "sidra":
                ponto = sidra.ultimo(s.codigo, obter=obter)
            elif s.sistema == "comexstat":
                ponto = comexstat.ultimo(enviar=enviar)
            else:
                endpoint, _, indicador = s.codigo.partition(":")
                ponto = olinda.ultimo(endpoint, indicador, obter=obter)
            saida.append((s, "ok", ponto))
        except ErroColeta as e:
            saida.append((s, f"erro: {e}", None))
    return saida
