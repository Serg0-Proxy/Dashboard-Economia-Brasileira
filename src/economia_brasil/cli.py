"""Comandos do terminal."""

from __future__ import annotations

import argparse
import sys
from datetime import date

from economia_brasil import __version__, catalogo, config
from economia_brasil.coleta import executar


def _cmd_catalogo(args: argparse.Namespace) -> int:
    series = catalogo.carregar()
    erros = catalogo.validar(series)
    if args.validar:
        for erro in erros:
            print(f"ERRO: {erro}", file=sys.stderr)
        if not erros:
            print(f"Catálogo ok: {len(series)} séries.")
        return 1 if erros else 0
    for s in series:
        print(f"{s.id:<22} {config.GRUPOS[s.grupo]:<24} {s.sistema:<10} {s.frequencia:<10} {s.coleta:<10} {s.status}")
    print(f"\n{len(series)} séries, {sum(s.status == 'confirmado' for s in series)} com código confirmado.")
    return 1 if erros else 0


def _cmd_coletar(args: argparse.Namespace) -> int:
    try:
        resultados = executar.coletar(args.serie, inicio=args.inicio)
    except ValueError as e:
        print(f"ERRO: {e}", file=sys.stderr)
        return 2
    for r in resultados:
        detalhe = f"{r.linhas} linhas" if r.status == "ok" else r.mensagem
        print(f"{r.serie_id:<22} {r.status:<9} {detalhe}")
    erros = [r for r in resultados if r.status == "erro"]
    if args.serie and any(r.status == "ignorada" for r in resultados):
        return 2
    return 1 if erros else 0


def _cmd_verificar(_: argparse.Namespace) -> int:
    saida = executar.verificar()
    for s, status, ponto in saida:
        ultimo = f"{ponto['data']}  {ponto.get('valor', ponto.get('mediana', ''))}" if ponto else ""
        print(f"{s.id:<22} {s.sistema:<7} {s.codigo:<42} {status:<8} {ultimo}")
    if any("HTTP 503" in st for _, st, _ in saida):
        print("\nO servidor devolveu HTTP 503 (indisponível). Costuma ser temporário: tente de novo em alguns minutos.")
    print("\nConfira se o último valor condiz com o indicador do catálogo antes de marcar a série como confirmada.")
    return 1 if any(st != "ok" for _, st, _ in saida) else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="economia", description="Dashboard da economia brasileira.")
    parser.add_argument("--versao", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("catalogo", help="lista as séries do catálogo")
    p.add_argument("--validar", action="store_true", help="só confere o catálogo e mostra os erros")
    p.set_defaults(func=_cmd_catalogo)
    c = sub.add_parser("coletar", help="coleta séries nas fontes e grava em data/series/")
    c.add_argument("--serie", action="append", metavar="ID", help="id da série (pode repetir); sem isso, coleta todas")
    c.add_argument("--inicio", type=date.fromisoformat, default=executar.INICIO_PADRAO, metavar="AAAA-MM-DD")
    c.set_defaults(func=_cmd_coletar)
    v = sub.add_parser("verificar", help="confere se os códigos das séries respondem nas fontes")
    v.set_defaults(func=_cmd_verificar)
    args = parser.parse_args(argv)
    return args.func(args)
