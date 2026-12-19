"""Comandos do terminal."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from economia_brasil import __version__, armazenamento, banco, build, catalogo, config, importar, metrics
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


def _cmd_importar(args: argparse.Namespace) -> int:
    codigo = 0
    for arquivo in args.arquivo:
        try:
            resultados = importar.importar(arquivo)
        except (importar.ErroImportacao, OSError) as e:
            print(f"ERRO: {arquivo.name}: {e}", file=sys.stderr)
            codigo = 1
            continue
        for r in resultados:
            periodo = f"{r.primeira_data} a {r.ultima_data}"
            print(f"{r.serie_id:<22} {r.linhas_do_arquivo} meses do arquivo ({periodo}); {r.total_no_csv} no CSV")
    return codigo


def _cmd_validar(_: argparse.Namespace) -> int:
    rel = armazenamento.validar()
    for aviso in rel.avisos:
        print(f"AVISO: {aviso}")
    for erro in rel.erros:
        print(f"ERRO: {erro}", file=sys.stderr)
    if not rel.erros:
        print(f"Dados ok ({len(rel.avisos)} aviso(s)).")
    return 1 if rel.erros else 0


def _cmd_banco(args: argparse.Namespace) -> int:
    con = banco.construir(destino=args.saida)
    total = con.execute("SELECT COUNT(*) FROM v_cobertura").fetchone()[0]
    con.close()
    print(f"Banco criado em {args.saida} com {total} séries.")
    return 0


def _cmd_status(_: argparse.Namespace) -> int:
    con = banco.construir()
    for id_, sistema, status, linhas, primeira, ultima in con.execute(banco.consulta("cobertura")):
        periodo = f"{primeira} a {ultima}" if linhas else "sem dados"
        print(f"{id_:<22} {sistema:<10} {status:<12} {linhas or 0:>6} linhas  {periodo}")
    con.close()
    return 0


INDICADORES_FOCUS = {"ipca": "focus_ipca", "pib": "focus_pib", "cambio": "focus_cambio", "selic": "focus_selic"}


def _fmt(valor: float | None) -> str:
    return "-" if valor is None else f"{valor:.2f}"


def _cmd_focus(args: argparse.Namespace) -> int:
    con = banco.construir()
    linhas = metrics.expectativa_realizado(con, INDICADORES_FOCUS[args.indicador])
    con.close()
    print(
        f"{'ano':<6}{'esperado (início)':>18}{'esperado (fim)':>16}{'realizado':>11}{'erro início':>13}{'erro fim':>10}"
    )
    for x in linhas:
        if args.desde and x.ano < args.desde:
            continue
        print(
            f"{x.ano:<6}{_fmt(x.esperado_inicio):>18}{_fmt(x.esperado_fim):>16}"
            f"{_fmt(x.realizado):>11}{_fmt(x.erro_inicio):>13}{_fmt(x.erro_fim):>10}"
        )
    return 0


def _cmd_conferir(_: argparse.Namespace) -> int:
    con = banco.construir()
    comparados, divergencias = metrics.conferir_ipca(con)
    con.close()
    for d in divergencias:
        mensagem = f"ERRO: IPCA 12 meses em {d.data}: publicado {d.publicado:.2f}, composto {d.composto:.2f}"
        print(mensagem, file=sys.stderr)
    if not divergencias:
        print(f"IPCA em 12 meses confere com o composto dos IPCAs mensais ({comparados} meses comparados).")
    return 1 if divergencias else 0


def _bi(valor: float | None) -> str:
    return "-" if valor is None else f"{valor / 1e9:.2f}"


def _cmd_resumo(_: argparse.Namespace) -> int:
    con = banco.construir()
    series = {s.id: s for s in catalogo.carregar()}
    for id_, s in series.items():
        if s.coleta == "semimanual" or s.sistema == "sgs":
            r = metrics.resumo(con, id_)
            if r:
                print(
                    f"{id_:<22} {r.data}  {r.valor:>14,.2f}  vs anterior {_fmt(r.variacao_vs_anterior):>9}"
                    f"  vs 1 ano antes {_fmt(r.variacao_vs_ano_anterior):>9}  ({s.unidade})"
                )
    if pib := metrics.resumo_pib(con):
        print(
            f"{'pib_trimestral':<22} {pib.data}  tri anterior {_fmt(pib.contra_trimestre_anterior)}"
            f"  mesmo tri {_fmt(pib.contra_mesmo_trimestre_ano_anterior)}"
            f"  4 tri {_fmt(pib.acumulado_4_trimestres)}  (%)"
        )
    if bal := metrics.resumo_balanca(con):
        print(
            f"{'balanca_saldo':<22} {bal.data}  saldo {_bi(bal.saldo)} bi  12m {_bi(bal.saldo_12m)} bi"
            f"  12m anteriores {_bi(bal.saldo_12m_ano_anterior)} bi  (US$)"
        )
    projecoes = metrics.focus_atual(con, a_partir_de=date.today().year)
    for x in projecoes:
        print(f"{x.serie_id:<22} Focus de {x.data} para {x.ano}: {x.mediana:.2f}")
    con.close()
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    rel = armazenamento.validar()
    if rel.erros:
        for erro in rel.erros:
            print(f"ERRO: {erro}", file=sys.stderr)
        print("Corrija os dados antes de gerar o dashboard (veja `economia validar`).", file=sys.stderr)
        return 1
    destino = build.escrever(args.saida, incluir_plotly=not args.sem_plotly)
    print(f"Dashboard gerado em {destino} ({destino.stat().st_size / 1e6:.1f} MB).")
    return 0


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
    i = sub.add_parser("importar-serasa", help="importa planilhas exportadas da Serasa para data/manual/")
    i.add_argument("arquivo", nargs="+", type=Path, help="arquivo .xlsx exportado em 'Gerar histórico de indicadores'")
    i.set_defaults(func=_cmd_importar)
    sub.add_parser("validar", help="confere os CSVs de data/series e data/manual").set_defaults(func=_cmd_validar)
    b = sub.add_parser("banco", help="recria o banco SQLite a partir dos CSVs")
    b.add_argument("--saida", type=Path, default=config.CAMINHO_BANCO)
    b.set_defaults(func=_cmd_banco)
    f = sub.add_parser("focus", help="expectativa do Focus x realizado, por ano")
    f.add_argument("indicador", choices=sorted(INDICADORES_FOCUS))
    f.add_argument("--desde", type=int, metavar="ANO")
    f.set_defaults(func=_cmd_focus)
    sub.add_parser("conferir", help="confere o IPCA em 12 meses contra o composto dos IPCAs mensais").set_defaults(
        func=_cmd_conferir
    )
    sub.add_parser("resumo", help="últimos valores, variações e projeções atuais do Focus").set_defaults(
        func=_cmd_resumo
    )
    g = sub.add_parser("build", help="gera o dashboard em um único arquivo HTML")
    g.add_argument("--saida", type=Path, default=config.RAIZ / "site" / "index.html")
    g.add_argument("--sem-plotly", action="store_true", help="não embute o Plotly.js (só para desenvolvimento)")
    g.set_defaults(func=_cmd_build)
    sub.add_parser("status", help="mostra a cobertura de cada série (consulta SQL)").set_defaults(func=_cmd_status)
    args = parser.parse_args(argv)
    return args.func(args)
