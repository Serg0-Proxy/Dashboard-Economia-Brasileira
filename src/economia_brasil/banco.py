"""Banco SQLite analítico, recriado a cada execução a partir dos CSVs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from economia_brasil import armazenamento, catalogo, config

PASTA_SQL = Path(__file__).resolve().parent / "sql"


def consulta(nome: str) -> str:
    return (PASTA_SQL / f"{nome}.sql").read_text(encoding="utf-8")


def _numero(texto: str) -> float | None:
    return float(texto) if texto != "" else None


def construir(
    raiz: Path | None = None,
    destino: str | Path = ":memory:",
    series: list[catalogo.Serie] | None = None,
) -> sqlite3.Connection:
    """Cria o banco (apagando o arquivo anterior, se houver) e carrega todos os CSVs existentes."""
    raiz = config.raiz_do_projeto(raiz)
    series = series if series is not None else catalogo.carregar()
    if destino != ":memory:":
        Path(destino).unlink(missing_ok=True)
    con = sqlite3.connect(destino)
    con.executescript(consulta("esquema"))
    con.executemany(
        "INSERT INTO series VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            tuple(getattr(s, c) or None if c in ("inicio", "url_fonte") else getattr(s, c) for c in catalogo.COLUNAS)
            for s in series
        ],
    )
    for s in series:
        if not armazenamento.caminho(s, raiz).exists():
            continue
        linhas = armazenamento.ler(s, raiz)
        if s.coleta == "semimanual" or s.sistema == "sgs":
            con.executemany(
                "INSERT INTO valores VALUES (?,?,?)", [(s.id, x["data"], float(x["valor"])) for x in linhas]
            )
        elif s.sistema == "sidra":
            con.executemany(
                "INSERT INTO pib VALUES (?,?,?,?)",
                [(s.id, x["data"], x["variavel"], float(x["valor"])) for x in linhas],
            )
        elif s.sistema == "comexstat":
            con.executemany(
                "INSERT INTO balanca VALUES (?,?,?,?,?)",
                [(s.id, x["data"], int(x["exportacao"]), int(x["importacao"]), int(x["saldo"])) for x in linhas],
            )
        elif s.sistema == "olinda":
            con.executemany(
                "INSERT INTO focus VALUES (?,?,?,?,?,?,?,?,?,?)",
                [
                    (
                        s.id, x["data"], x["ano_referencia"], float(x["mediana"]), _numero(x["media"]),
                        _numero(x["desvio_padrao"]), _numero(x["minimo"]), _numero(x["maximo"]),
                        int(float(x["respondentes"])) if x["respondentes"] != "" else None, x["base_calculo"],
                    )
                    for x in linhas
                ],
            )  # fmt: skip
    con.commit()
    return con
