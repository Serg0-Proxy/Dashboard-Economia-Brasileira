"""Monta o dashboard: um único arquivo HTML, offline, com gráficos, tabelas e textos já calculados em Python."""

from __future__ import annotations

import base64
import csv as csvlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.io as pio
from jinja2 import Environment, FileSystemLoader, select_autoescape
from plotly.offline import get_plotlyjs

from economia_brasil import banco, cartoes, catalogo, charts, config, conteudo, dados, formato, metrics, tabelas

PASTA_MODELOS = Path(__file__).resolve().parent / "templates"


@dataclass
class Bloco:
    id: str
    titulo: str
    descricao: str
    fonte: str
    dado_ate: str
    nota: str = ""


def _json_compacto(objeto) -> str:
    texto = json.dumps(objeto, ensure_ascii=False, separators=(",", ":"))
    return texto.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _fonte_css() -> str:
    pasta = PASTA_MODELOS / "fontes"
    estilos = (("400-normal", "normal", 400), ("400-italic", "italic", 400), ("700-normal", "normal", 700))
    partes = []
    for arquivo, estilo, peso in estilos:
        dados_b64 = base64.b64encode((pasta / f"eb-garamond-latin-{arquivo}.woff2").read_bytes()).decode()
        partes.append(
            f"@font-face{{font-family:'EB Garamond';font-style:{estilo};font-weight:{peso};font-display:swap;"
            f"src:url(data:font/woff2;base64,{dados_b64}) format('woff2');}}"
        )
    return "".join(partes)


def _locale_js() -> str:
    original = (PASTA_MODELOS / "locale-pt-br.js").read_text(encoding="utf-8")
    return "(function(){var module={exports:{}};" + original + ";Plotly.register(module.exports);})();"


def ultimas_coletas(raiz: Path) -> dict[str, str]:
    """Data (ISO) da última coleta bem-sucedida ou importação de cada série, lida dos logs em `data/`."""
    resultado: dict[str, str] = {}
    logs = (
        (raiz / "data" / "coleta_log.csv", "coletado_em", "status"),
        (raiz / "data" / "manual" / "importacoes.csv", "importado_em", None),
    )
    for arquivo, campo_data, campo_status in logs:
        if not arquivo.exists():
            continue
        with arquivo.open(encoding="utf-8", newline="") as f:
            for linha in csvlib.DictReader(f):
                if campo_status and linha[campo_status] != "ok":
                    continue
                dia = linha[campo_data][:10]
                resultado[linha["serie_id"]] = max(dia, resultado.get(linha["serie_id"], ""))
    return resultado


def _fontes_dos_blocos(con: sqlite3.Connection) -> dict[str, tuple[pd.DataFrame, dict[str, int], str]]:
    """Para cada bloco: tabela completa, casas decimais por coluna e tipo de data (dia, mes, trimestre)."""
    s = lambda id_: dados.serie(con, id_)  # noqa: E731
    junto = tabelas.juntar
    pib = dados.pib(con).rename(
        columns={
            "contra_trimestre_anterior": "Contra o trimestre anterior (%)",
            "contra_mesmo_trimestre": "Contra o mesmo trimestre do ano anterior (%)",
            "acumulado_4_trimestres": "Acumulado em 4 trimestres (%)",
        }
    )
    balanca = dados.balanca(con).rename(
        columns={
            "exportacao": "Exportações (US$ bi)",
            "importacao": "Importações (US$ bi)",
            "saldo": "Saldo do mês (US$ bi)",
            "saldo_12m": "Saldo em 12 meses (US$ bi)",
        }
    )

    def uma(nome, id_, casas, tipo):
        return junto({nome: s(id_)}), {nome: casas}, tipo

    return {
        "ipca": (
            junto({"No mês (%)": s("ipca_mensal"), "Em 12 meses (%)": s("ipca_12m")}),
            {"No mês (%)": 2, "Em 12 meses (%)": 2},
            "mes",
        ),
        "selic": uma("Meta da Selic (% ao ano)", "selic_meta", 2, "dia"),
        "pib": (pib, {c: 1 for c in pib.columns if c != "data"}, "trimestre"),
        "desocupacao": uma("Taxa de desocupação (%)", "desocupacao_pnadc", 1, "mes"),
        "cambio": uma("Dólar, PTAX venda (R$)", "cambio_ptax", 4, "dia"),
        "balanca": (balanca, {c: 2 for c in balanca.columns if c != "data"}, "mes"),
        "divida": (
            junto(
                {"Dívida bruta (% do PIB)": s("divida_bruta_pib"), "Dívida líquida (% do PIB)": s("divida_liquida_pib")}
            ),
            {"Dívida bruta (% do PIB)": 1, "Dívida líquida (% do PIB)": 1},
            "mes",
        ),
        "inadimplencia": (
            junto(
                {
                    "Total (%)": s("inadimplencia_total"),
                    "Pessoas físicas (%)": s("inadimplencia_pf"),
                    "Pessoas jurídicas (%)": s("inadimplencia_pj"),
                }
            ),
            {"Total (%)": 2, "Pessoas físicas (%)": 2, "Pessoas jurídicas (%)": 2},
            "mes",
        ),
        "cnpjs_negativados": uma("CNPJs negativados", "cnpjs_negativados", 0, "mes"),
        "rj_processos": uma("Processos", "rj_processos", 0, "mes"),
        "rj_cnpjs": uma("CNPJs", "rj_cnpjs", 0, "mes"),
    }


def _com_unidade(rotulo: str, unidade: str) -> str:
    unidade = unidade.strip()
    return f"{rotulo} ({unidade})" if unidade else rotulo


def _pagina_focus(con: sqlite3.Connection, figuras: dict, tabs: dict, csvs: dict, ano_atual: int) -> list[dict]:
    regras: dict[str, list[str]] = {}
    consulta = "SELECT DISTINCT serie_id, regra FROM v_realizado_anual ORDER BY serie_id, regra"
    for serie_id, regra in con.execute(consulta):
        regras.setdefault(serie_id, []).append(regra)
    projecoes = metrics.focus_atual(con, a_partir_de=ano_atual)
    saida = []
    for id_, (nome, sufixo, sufixo_erro) in charts.INDICADORES_FOCUS.items():
        completos = dados.expectativa_realizado(con, id_).dropna(subset=["realizado"])
        rotulos = {
            "esperado_inicio": _com_unidade("Esperado no início", sufixo),
            "esperado_fim": _com_unidade("Esperado no fim", sufixo),
            "realizado": _com_unidade("Realizado", sufixo),
            "erro_inicio": _com_unidade("Erro do início", sufixo_erro),
            "erro_fim": _com_unidade("Erro do fim", sufixo_erro),
        }
        exibicao = completos.rename(columns=rotulos)
        tabs[f"{id_}_anos"] = tabs[f"{id_}_erros"] = tabelas.formatar(
            exibicao, dict.fromkeys(rotulos.values(), 2), "ano", coluna_data="ano"
        )
        csvs[f"{id_}_anos"] = csvs[f"{id_}_erros"] = tabelas.csv(completos)
        ultimo = str(int(completos["ano"].max()))
        fonte = "Banco Central (Focus) e fontes do realizado"
        anos = sorted(int(k.rsplit("_", 1)[1]) for k in figuras if k.startswith(f"{id_}_traj_"))
        saida.append(
            {
                "id": id_,
                "nome": nome,
                "descricao": f"{conteudo.DESCRICAO_FOCUS[id_]} Realizado: {'; '.join(regras.get(id_, []))}.",
                "anos": Bloco(
                    f"{id_}_anos",
                    f"{nome}: esperado e realizado por ano",
                    conteudo.DESCRICAO_ANOS,
                    fonte,
                    ultimo,
                ),
                "erros": Bloco(
                    f"{id_}_erros",
                    f"{nome}: erro da expectativa",
                    conteudo.DESCRICAO_ERROS,
                    fonte,
                    ultimo,
                ),
                "anos_trajetoria": list(reversed(anos)),
                "projecoes": [
                    {"ano": x.ano, "mediana": formato.numero(x.mediana, 2), "data": formato.data_br(x.data)}
                    for x in projecoes
                    if x.serie_id == id_
                ],
            }
        )
    return saida


def _pagina_metodologia(con: sqlite3.Connection, raiz: Path) -> tuple[list[dict], str]:
    cobertura = {x[0]: x for x in con.execute("SELECT serie_id, linhas, primeira, ultima FROM v_cobertura")}
    coletas = ultimas_coletas(raiz)
    linhas = []
    for serie in catalogo.carregar():
        _, n, primeira, ultima = cobertura.get(serie.id, (serie.id, 0, None, None))
        periodo = f"{formato.data_br(primeira)} a {formato.data_br(ultima)}" if n else "sem dados"
        linhas.append(
            {
                "nome": serie.nome,
                "fonte": serie.fonte,
                "frequencia": serie.frequencia,
                "unidade": serie.unidade,
                "periodo": periodo,
                "coletado": formato.data_br(coletas[serie.id]) if serie.id in coletas else "-",
                "origem": "planilha exportada" if serie.coleta == "semimanual" else "API",
            }
        )
    return linhas, (formato.data_br(max(coletas.values())) if coletas else "")


def montar(
    con: sqlite3.Connection, raiz: Path | None = None, hoje: date | None = None, incluir_plotly: bool = True
) -> str:
    """Devolve o HTML completo do dashboard. Exige os CSVs de todas as séries (rode `economia validar` antes)."""
    raiz = config.raiz_do_projeto(raiz)
    hoje = hoje or date.today()
    figuras = charts.todos(con, hoje.year)
    tabs, csvs, ate = {}, {}, {}
    for id_, (df, casas, tipo) in _fontes_dos_blocos(con).items():
        tabs[id_] = tabelas.formatar(df, casas, tipo)
        csvs[id_] = tabelas.csv(df)
        ate[id_] = tabelas.dado_ate(df, tipo)

    blocos = {
        pagina: [
            Bloco(b["id"], b["titulo"], b["descricao"], b["fonte"], ate[b["id"]], b.get("nota", "")) for b in lista
        ]
        for pagina, lista in conteudo.BLOCOS.items()
    }
    series_temporais = [b.id for lista in blocos.values() for b in lista]
    faixas = {chave: opcoes for chave in series_temporais if (opcoes := charts.faixas(figuras[chave]))}
    focus = _pagina_focus(con, figuras, tabs, csvs, hoje.year)
    metodologia, coleta_em = _pagina_metodologia(con, raiz)

    dados_pagina = {
        "figuras": {k: json.loads(pio.to_json(f, validate=False)) for k, f in figuras.items()},
        "faixas": faixas,
        "tabelas": tabs,
        "csv": csvs,
    }
    ambiente = Environment(loader=FileSystemLoader(PASTA_MODELOS), autoescape=select_autoescape(["j2", "html"]))
    return ambiente.get_template("index.html.j2").render(
        paginas=conteudo.PAGINAS,
        github=conteudo.GITHUB,
        cartoes=cartoes.cartoes(con),
        destaques=cartoes.destaques(con),
        blocos=blocos,
        focus=focus,
        metodologia=metodologia,
        notas=conteudo.NOTAS_METODOLOGIA,
        atualizado_em=coleta_em or formato.data_br(hoje.isoformat()),
        css=(PASTA_MODELOS / "estilo.css").read_text(encoding="utf-8"),
        fontes_css=_fonte_css(),
        js=(PASTA_MODELOS / "app.js").read_text(encoding="utf-8"),
        plotly_js=get_plotlyjs() if incluir_plotly else "",
        locale_js=_locale_js() if incluir_plotly else "",
        dados_json=_json_compacto(dados_pagina),
    )


def escrever(destino: Path, raiz: Path | None = None, hoje: date | None = None, incluir_plotly: bool = True) -> Path:
    """Gera o dashboard em `destino` (cria a pasta, se preciso) e devolve o caminho."""
    raiz = config.raiz_do_projeto(raiz)
    con = banco.construir(raiz)
    try:
        html = montar(con, raiz, hoje, incluir_plotly)
    finally:
        con.close()
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(html, encoding="utf-8")
    return destino
