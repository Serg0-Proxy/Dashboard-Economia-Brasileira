"""Importa as planilhas exportadas da Serasa Experian (coleta semimanual) para `data/manual/`."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from economia_brasil import config
from economia_brasil.coleta.executar import escrever_csv

COLUNAS = ("data", "valor")
COLUNAS_LOG = ("importado_em", "serie_id", "arquivo", "linhas_do_arquivo", "primeira_data", "ultima_data")


class ErroImportacao(Exception):
    """Planilha fora do formato esperado."""


@dataclass(frozen=True)
class Alvo:
    serie_id: str
    aba: str
    coluna: int  # 1 = A
    rotulos: tuple[str, ...]  # textos que precisam aparecer no cabeçalho (linhas 1 a 6) dessa coluna
    fator: int  # multiplica o valor da planilha (milhões -> unidades)


ARQUIVOS = {
    "inadimplencia das empresas": [
        Alvo("cnpjs_negativados", "Empresas Inadimplentes", 2, ("Empresas Inadimplentes (milhões)",), 1_000_000),
    ],
    "falencias e recuperacoes": [
        Alvo("rj_processos", "Total de Processos", 2, ("Recuperações Judiciais", "Requeridas"), 1),
        Alvo("rj_cnpjs", "Total de CNPJs_mensal", 5, ("Recuperações Judiciais", "Requeridas"), 1),
    ],
}


@dataclass(frozen=True)
class ResultadoImportacao:
    serie_id: str
    linhas_do_arquivo: int
    primeira_data: str
    ultima_data: str
    total_no_csv: int


def _tipo(wb: Any) -> list[Alvo]:
    abas = set(wb.sheetnames)
    if "Empresas Inadimplentes" in abas:
        return ARQUIVOS["inadimplencia das empresas"]
    if {"Total de Processos", "Total de CNPJs_mensal"} <= abas:
        return ARQUIVOS["falencias e recuperacoes"]
    raise ErroImportacao(f"planilha não reconhecida; abas encontradas: {sorted(abas)}")


def _ler_aba(ws: Any, alvo: Alvo) -> dict[date, int]:
    cabecalho = {
        str(c.value).strip()
        for linha in ws.iter_rows(min_row=1, max_row=6, min_col=alvo.coluna, max_col=alvo.coluna)
        for c in linha
        if c.value is not None
    }
    faltando = [r for r in alvo.rotulos if r not in cabecalho]
    if faltando:
        raise ErroImportacao(
            f"aba {alvo.aba!r}, coluna {alvo.coluna}: cabeçalho sem {faltando}; achei {sorted(cabecalho)}"
        )
    valores: dict[date, int] = {}
    for linha in ws.iter_rows(values_only=True):
        mes = linha[0]
        if not isinstance(mes, datetime):
            continue
        bruto = linha[alvo.coluna - 1]
        if bruto is None or str(bruto).strip().lower() == "n.d.":
            continue  # mês ainda não divulgado
        if isinstance(bruto, bool) or not isinstance(bruto, int | float):
            raise ErroImportacao(f"aba {alvo.aba!r}, {mes:%Y-%m}: valor não numérico {bruto!r}")
        valores[date(mes.year, mes.month, 1)] = round(bruto * alvo.fator)
    if not valores:
        raise ErroImportacao(f"aba {alvo.aba!r}: nenhum mês com valor")
    return valores


def _csv_existente(caminho: Path) -> dict[str, str]:
    if not caminho.exists():
        return {}
    with caminho.open(encoding="utf-8", newline="") as f:
        return {linha["data"]: linha["valor"] for linha in csv.DictReader(f)}


def importar(arquivo: Path, *, raiz: Path | None = None) -> list[ResultadoImportacao]:
    """Lê a planilha e atualiza `data/manual/<serie>.csv`: meses do arquivo substituem os antigos (a Serasa revisa
    números), meses que só existem no CSV são mantidos."""
    raiz = config.raiz_do_projeto(raiz)
    try:
        wb = load_workbook(arquivo, data_only=True, read_only=False)
    except Exception as e:  # openpyxl levanta vários tipos para arquivo inválido
        raise ErroImportacao(f"não consegui abrir {arquivo.name}: {e}") from e
    resultados = []
    for alvo in _tipo(wb):
        if alvo.aba not in wb.sheetnames:
            raise ErroImportacao(f"aba {alvo.aba!r} ausente em {arquivo.name}")
        novos = _ler_aba(wb[alvo.aba], alvo)
        destino = raiz / "data" / "manual" / f"{alvo.serie_id}.csv"
        todos = _csv_existente(destino)
        todos.update({d.isoformat(): str(v) for d, v in novos.items()})
        escrever_csv(destino, COLUNAS, [{"data": d, "valor": todos[d]} for d in sorted(todos)])
        meses = sorted(novos)
        r = ResultadoImportacao(alvo.serie_id, len(novos), meses[0].isoformat(), meses[-1].isoformat(), len(todos))
        resultados.append(r)
        _registrar(raiz / "data" / "manual" / "importacoes.csv", arquivo.name, r)
    return resultados


def _registrar(log: Path, arquivo: str, r: ResultadoImportacao) -> None:
    novo = not log.exists()
    with log.open("a", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f, lineterminator="\n")
        if novo:
            escritor.writerow(COLUNAS_LOG)
        escritor.writerow(
            [
                datetime.now().astimezone().isoformat(timespec="seconds"),
                r.serie_id,
                arquivo,
                r.linhas_do_arquivo,
                r.primeira_data,
                r.ultima_data,
            ]
        )
