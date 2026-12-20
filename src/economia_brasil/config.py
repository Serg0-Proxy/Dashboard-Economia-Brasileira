"""Constantes do projeto: caminhos e valores aceitos no catálogo de séries."""

from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CAMINHO_CATALOGO = RAIZ / "data" / "catalogo_series.csv"
PASTA_SERIES = RAIZ / "data" / "series"
PASTA_MANUAL = RAIZ / "data" / "manual"
CAMINHO_BANCO = RAIZ / "data" / "economia.db"


def raiz_do_projeto(raiz: Path | None = None) -> Path:
    """A raiz pedida ou, se não houver, a do projeto (lida na hora, para poder ser trocada nos testes)."""
    return raiz if raiz is not None else RAIZ


GRUPOS = {
    "precos_juros": "Preços e juros",
    "atividade_emprego": "Atividade e emprego",
    "expectativas": "Expectativas do mercado",
    "externo": "Setor externo",
    "contas_publicas": "Contas públicas",
    "credito_empresas": "Crédito e empresas",
}
SISTEMAS = ("sgs", "sidra", "olinda", "comexstat", "serasa")
FREQUENCIAS = ("diaria", "semanal", "mensal", "trimestral", "anual")
COLETAS = ("api", "semimanual")
STATUS = ("confirmado", "a_confirmar")
