"""Catálogo de séries: a tabela de metadados que descreve cada indicador, sua fonte e sua frequência."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from economia_brasil import config
from economia_brasil.coleta import sidra
from economia_brasil.coleta.http import ErroColeta

COLUNAS = (
    "id",
    "nome",
    "grupo",
    "fonte",
    "sistema",
    "codigo",
    "frequencia",
    "unidade",
    "inicio",
    "coleta",
    "url_fonte",
    "status",
)


@dataclass(frozen=True)
class Serie:
    id: str
    nome: str
    grupo: str
    fonte: str
    sistema: str
    codigo: str
    frequencia: str
    unidade: str
    inicio: str
    coleta: str
    url_fonte: str
    status: str


def carregar(caminho: Path | None = None) -> list[Serie]:
    """Lê o CSV do catálogo. Não valida: use `validar`."""
    caminho = caminho or config.CAMINHO_CATALOGO
    with caminho.open(encoding="utf-8", newline="") as f:
        leitor = csv.DictReader(f)
        if tuple(leitor.fieldnames or ()) != COLUNAS:
            raise ValueError(f"colunas do catálogo diferentes do esperado: {leitor.fieldnames}")
        return [Serie(**linha) for linha in leitor]


def validar(series: list[Serie]) -> list[str]:
    """Devolve a lista de problemas encontrados (vazia se o catálogo está correto)."""
    erros: list[str] = []
    vistos: set[str] = set()
    for s in series:
        if not re.fullmatch(r"[a-z0-9_]+", s.id):
            erros.append(f"{s.id!r}: id deve usar só letras minúsculas, números e _")
        if s.id in vistos:
            erros.append(f"{s.id}: id duplicado")
        vistos.add(s.id)
        for campo in ("nome", "fonte", "codigo", "unidade"):
            if not getattr(s, campo).strip():
                erros.append(f"{s.id}: campo {campo} vazio")
        if s.grupo not in config.GRUPOS:
            erros.append(f"{s.id}: grupo inválido ({s.grupo})")
        if s.sistema not in config.SISTEMAS:
            erros.append(f"{s.id}: sistema inválido ({s.sistema})")
        if s.frequencia not in config.FREQUENCIAS:
            erros.append(f"{s.id}: frequência inválida ({s.frequencia})")
        if s.coleta not in config.COLETAS:
            erros.append(f"{s.id}: coleta inválida ({s.coleta})")
        if s.status not in config.STATUS:
            erros.append(f"{s.id}: status inválido ({s.status})")
        if s.inicio and not re.fullmatch(r"\d{4}-\d{2}", s.inicio):
            erros.append(f"{s.id}: início deve ser AAAA-MM ({s.inicio})")
        if s.coleta == "semimanual" and not s.url_fonte:
            erros.append(f"{s.id}: coleta semimanual exige url_fonte")
        if s.status == "confirmado" and not s.url_fonte:
            erros.append(f"{s.id}: série confirmada exige url_fonte")
        if s.sistema == "sgs" and not s.codigo.isdigit():
            erros.append(f"{s.id}: código SGS deve ser numérico ({s.codigo})")
        if s.sistema == "sidra":
            try:
                sidra.interpretar_codigo(s.codigo)
            except ErroColeta as e:
                erros.append(f"{s.id}: {e}")
    return erros
