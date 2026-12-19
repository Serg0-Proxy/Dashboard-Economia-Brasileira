"""Gráficos Plotly no estilo editorial de jornal: fundo creme, serifa e vinho como cor de destaque.

Regras visuais: vinho é o principal; cinza quente, a comparação; a expectativa do Focus é sempre tracejada
e o realizado, sempre sólido. Cada função recebe tabelas do pandas já prontas e devolve uma `Figure`.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

FUNDO = "#FFF1E5"
TEXTO = "#33302E"
SECUNDARIO = "#66605C"
GRADE = "#E6D9CE"
VINHO = "#990F3D"
CINZA = "#8C857F"
PETROLEO = "#0D7680"
FONTE = "EB Garamond, Georgia, 'Times New Roman', serif"
ALTURA = 340


def _base(altura: int = ALTURA, legenda: bool = True) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        height=altura,
        margin={"l": 48, "r": 84, "t": 36 if legenda else 12, "b": 36},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": FONTE, "size": 14, "color": TEXTO},
        separators=",.",
        hovermode="x unified",
        dragmode=False,
        hoverlabel={"bgcolor": "#FFFFFF", "bordercolor": GRADE, "font": {"family": FONTE, "size": 13, "color": TEXTO}},
        showlegend=legenda,
        legend={"orientation": "h", "x": 0, "y": 1.12, "xanchor": "left", "font": {"size": 13}},
    )
    fig.update_xaxes(showgrid=False, linecolor=TEXTO, ticks="outside", tickcolor=TEXTO, tickfont={"color": SECUNDARIO})
    fig.update_yaxes(
        gridcolor=GRADE, zeroline=True, zerolinecolor=CINZA, zerolinewidth=1, tickfont={"color": SECUNDARIO}
    )
    return fig


def _exigir(df, nome: str) -> None:
    if df is None or len(df) == 0:
        raise ValueError(f"sem dados para o gráfico de {nome}")


def _formato(sufixo: str, casas: int = 2) -> str:
    return f"%{{y:.{casas}f}}{sufixo}<extra></extra>"


def _marca_ultimo(
    fig: go.Figure, df, coluna: str = "valor", sufixo: str = "", cor: str = VINHO, casas: int = 2
) -> None:
    ultimo = df.iloc[-1]
    fig.add_trace(
        go.Scatter(
            x=[ultimo["data"]],
            y=[ultimo[coluna]],
            mode="markers+text",
            marker={"color": cor, "size": 8},
            text=[f"{ultimo[coluna]:.{casas}f}{sufixo}".replace(".", ",")],
            textposition="middle right",
            textfont={"color": cor, "size": 13},
            showlegend=False,
            hoverinfo="skip",
        )
    )


def linha(df, nome: str, sufixo: str = "", cor: str = VINHO, degrau: bool = False, casas: int = 2) -> go.Figure:
    """Uma série como linha, com o último ponto destacado."""
    _exigir(df, nome)
    fig = _base(legenda=False)
    fig.add_trace(
        go.Scatter(
            x=df["data"],
            y=df["valor"],
            name=nome,
            mode="lines",
            line={"color": cor, "width": 2.4, "shape": "hv" if degrau else "linear"},
            hovertemplate=_formato(sufixo, casas),
        )
    )
    _marca_ultimo(fig, df, sufixo=sufixo, cor=cor, casas=casas)
    fig.update_yaxes(ticksuffix=sufixo)
    return fig


def linhas(series: list[tuple[str, object, str]], sufixo: str = "", casas: int = 2) -> go.Figure:
    """Várias séries como linhas: lista de (nome, tabela com `data` e `valor`, cor)."""
    fig = _base()
    for nome, df, cor in series:
        _exigir(df, nome)
        fig.add_trace(
            go.Scatter(
                x=df["data"],
                y=df["valor"],
                name=nome,
                mode="lines",
                line={"color": cor, "width": 2.4},
                hovertemplate=_formato(sufixo, casas),
            )  # fmt: skip
        )
    fig.update_yaxes(ticksuffix=sufixo)
    return fig


def ipca(mensal, doze_meses) -> go.Figure:
    """IPCA: variação em 12 meses (linha vinho) e, quando houver, a variação de cada mês (barras cinza)."""
    _exigir(doze_meses, "IPCA em 12 meses")
    fig = _base()
    if mensal is not None and len(mensal):
        fig.add_trace(
            go.Bar(
                x=mensal["data"], y=mensal["valor"], name="No mês", marker={"color": GRADE}, hovertemplate=_formato("%")
            )
        )
    fig.add_trace(
        go.Scatter(
            x=doze_meses["data"],
            y=doze_meses["valor"],
            name="Em 12 meses",
            mode="lines",
            line={"color": VINHO, "width": 2.6},
            hovertemplate=_formato("%"),
        )  # fmt: skip
    )
    _marca_ultimo(fig, doze_meses, sufixo="%")
    fig.update_yaxes(ticksuffix="%")
    return fig


def pib(df) -> go.Figure:
    """PIB: variação contra o trimestre anterior (barras) e acumulada em 4 trimestres (linha)."""
    _exigir(df, "PIB")
    fig = _base()
    cores = [VINHO if v < 0 else CINZA for v in df["contra_trimestre_anterior"]]
    fig.add_trace(
        go.Bar(
            x=df["data"],
            y=df["contra_trimestre_anterior"],
            name="Contra o trimestre anterior",
            marker={"color": cores},
            hovertemplate=_formato("%", 1),
        )  # fmt: skip
    )
    fig.add_trace(
        go.Scatter(
            x=df["data"],
            y=df["acumulado_4_trimestres"],
            name="Acumulado em 4 trimestres",
            mode="lines",
            line={"color": TEXTO, "width": 2.2},
            hovertemplate=_formato("%", 1),
        )  # fmt: skip
    )
    fig.update_yaxes(ticksuffix="%")
    return fig


def balanca(df) -> go.Figure:
    """Balança comercial em US$ bilhões: saldo acumulado em 12 meses (em cima) e saldo de cada mês (embaixo)."""
    _exigir(df, "balança comercial")
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.65, 0.35], vertical_spacing=0.08)
    anos = df.dropna(subset=["saldo_12m"])
    fig.add_trace(
        go.Scatter(
            x=anos["data"], y=anos["saldo_12m"], name="Acumulado em 12 meses", mode="lines",
            line={"color": VINHO, "width": 2.6}, hovertemplate=_formato(" bi", 1),
        ),
        row=1, col=1,
    )  # fmt: skip
    fig.add_trace(
        go.Bar(
            x=df["data"], y=df["saldo"], name="Saldo do mês", marker={"color": CINZA}, hovertemplate=_formato(" bi", 1)
        ),
        row=2,
        col=1,
    )
    base = _base(altura=ALTURA + 60)
    fig.update_layout(base.layout)
    fig.update_yaxes(
        gridcolor=GRADE, zeroline=True, zerolinecolor=CINZA, ticksuffix=" bi", tickfont={"color": SECUNDARIO}
    )
    fig.update_xaxes(showgrid=False, linecolor=TEXTO, tickfont={"color": SECUNDARIO})
    return fig


def barras(df, nome: str, cor: str = VINHO, sufixo: str = "") -> go.Figure:
    """Uma série como barras mensais."""
    _exigir(df, nome)
    fig = _base(legenda=False)
    fig.add_trace(
        go.Bar(x=df["data"], y=df["valor"], name=nome, marker={"color": cor}, hovertemplate=_formato(sufixo, 0))
    )
    fig.update_yaxes(ticksuffix=sufixo)
    return fig


def focus_trajetoria(trajetoria, realizado: float | None, ano: int, sufixo: str = "") -> go.Figure:
    """Como a expectativa do Focus para `ano` mudou ao longo do tempo (tracejada) e o resultado do ano (sólido)."""
    fig = _base()
    fig.add_trace(
        go.Scatter(
            x=trajetoria["data"],
            y=trajetoria["mediana"],
            name=f"Focus: expectativa para {ano}",
            mode="lines",
            line={"color": CINZA, "width": 2.2, "dash": "dash"},
            hovertemplate=_formato(sufixo),
        )  # fmt: skip
    )
    if realizado is not None:
        x = [trajetoria["data"].iloc[0], trajetoria["data"].iloc[-1]]
        fig.add_trace(
            go.Scatter(
                x=x,
                y=[realizado, realizado],
                name=f"Realizado em {ano}",
                mode="lines",
                line={"color": VINHO, "width": 2.8},
                hovertemplate=_formato(sufixo),
            )  # fmt: skip
        )
    fig.update_yaxes(ticksuffix=sufixo)
    return fig


def focus_anos(df, sufixo: str = "") -> go.Figure:
    """Por ano: o que o Focus esperava no início e no fim do ano (tracejadas) e o realizado (sólida)."""
    _exigir(df, "expectativa x realizado")
    fig = _base()
    fig.add_trace(
        go.Scatter(
            x=df["ano"],
            y=df["esperado_inicio"],
            name="Esperado no início do ano",
            mode="lines+markers",
            line={"color": CINZA, "width": 2, "dash": "dash"},
            marker={"size": 6},
            hovertemplate=_formato(sufixo),
        )  # fmt: skip
    )
    fig.add_trace(
        go.Scatter(
            x=df["ano"],
            y=df["esperado_fim"],
            name="Esperado no fim do ano",
            mode="lines+markers",
            line={"color": TEXTO, "width": 2, "dash": "dot"},
            marker={"size": 6},
            hovertemplate=_formato(sufixo),
        )  # fmt: skip
    )
    fig.add_trace(
        go.Scatter(
            x=df["ano"],
            y=df["realizado"],
            name="Realizado",
            mode="lines+markers",
            line={"color": VINHO, "width": 3},
            marker={"size": 8},
            hovertemplate=_formato(sufixo),
        )  # fmt: skip
    )
    fig.update_xaxes(dtick=1, tickformat="d")
    fig.update_yaxes(ticksuffix=sufixo)
    return fig


def focus_erros(df, sufixo: str = "") -> go.Figure:
    """Erro (realizado menos esperado) por ano, no início e no fim do ano."""
    _exigir(df, "erro do Focus")
    fig = _base()
    fig.add_trace(
        go.Bar(
            x=df["ano"],
            y=df["erro_inicio"],
            name="Erro da expectativa do início",
            marker={"color": CINZA},
            hovertemplate=_formato(sufixo),
        )
    )
    fig.add_trace(
        go.Bar(
            x=df["ano"],
            y=df["erro_fim"],
            name="Erro da expectativa do fim",
            marker={"color": VINHO},
            hovertemplate=_formato(sufixo),
        )
    )
    fig.update_layout(barmode="group")
    fig.update_xaxes(dtick=1, tickformat="d")
    fig.update_yaxes(ticksuffix=sufixo)
    return fig


def sparkline(df, cor: str = VINHO, ultimos: int = 36) -> go.Figure:
    """Mini-gráfico sem eixos para os cartões da visão geral."""
    _exigir(df, "sparkline")
    recorte = df.tail(ultimos)
    fig = _base(altura=60, legenda=False)
    fig.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0}, hovermode=False)
    fig.add_trace(go.Scatter(x=recorte["data"], y=recorte["valor"], mode="lines", line={"color": cor, "width": 2}))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


ANOS_TRAJETORIA = 10
INDICADORES_FOCUS = {  # id do Focus -> (nome, sufixo da unidade, sufixo do erro)
    "focus_ipca": ("IPCA", "%", " p.p."),
    "focus_pib": ("PIB", "%", " p.p."),
    "focus_selic": ("Selic", "%", " p.p."),
    "focus_cambio": ("Câmbio", "", ""),
}


def todos(con, ano_corrente: int) -> dict[str, go.Figure]:
    """Todos os gráficos do dashboard, por chave. Falha com `ValueError` se faltar dado de alguma série."""
    from economia_brasil import dados

    s = lambda id_: dados.serie(con, id_)  # noqa: E731
    mensal = s("ipca_mensal")
    figuras = {
        "ipca": ipca(mensal if len(mensal) else None, s("ipca_12m")),
        "selic": linha(s("selic_meta"), "Meta da Selic", "%", degrau=True),
        "pib": pib(dados.pib(con)),
        "desocupacao": linha(s("desocupacao_pnadc"), "Taxa de desocupação", "%", casas=1),
        "cambio": linha(s("cambio_ptax"), "Dólar (PTAX)", "", casas=2),
        "balanca": balanca(dados.balanca(con)),
        "divida": linhas(
            [("Dívida bruta", s("divida_bruta_pib"), VINHO), ("Dívida líquida", s("divida_liquida_pib"), PETROLEO)],
            "%",
            1,
        ),
        "inadimplencia": linhas(
            [
                ("Total", s("inadimplencia_total"), TEXTO),
                ("Pessoas físicas", s("inadimplencia_pf"), VINHO),
                ("Pessoas jurídicas", s("inadimplencia_pj"), PETROLEO),
            ],
            "%",
        ),
        "cnpjs_negativados": linha(s("cnpjs_negativados"), "CNPJs negativados", "", casas=0),
        "rj_processos": barras(s("rj_processos"), "Pedidos de recuperação judicial (processos)"),
        "rj_cnpjs": barras(s("rj_cnpjs"), "Pedidos de recuperação judicial (CNPJs)", cor=CINZA),
    }
    for id_, (_, sufixo, sufixo_erro) in INDICADORES_FOCUS.items():
        tabela = dados.expectativa_realizado(con, id_)
        completos = tabela.dropna(subset=["realizado"])
        figuras[f"{id_}_anos"] = focus_anos(completos, sufixo)
        figuras[f"{id_}_erros"] = focus_erros(completos, sufixo_erro)
        for _, linha_ in tabela[tabela["ano"] >= ano_corrente - ANOS_TRAJETORIA].iterrows():
            realizado = None if linha_["realizado"] != linha_["realizado"] else float(linha_["realizado"])
            traj = dados.trajetoria_focus(con, id_, int(linha_["ano"]))
            figuras[f"{id_}_traj_{int(linha_['ano'])}"] = focus_trajetoria(traj, realizado, int(linha_["ano"]), sufixo)
    return figuras


def faixas(fig: go.Figure, anos: tuple[int, ...] = (10, 5, 2)) -> list[dict]:
    """Opções de período de um gráfico de série temporal, com os ajustes de eixo já calculados.

    Cada opção traz `rotulo` e `ajustes` (argumento de `Plotly.relayout`): o intervalo do eixo x e o do eixo y
    ajustado aos pontos visíveis. A primeira opção, "Tudo", volta ao automático. Só aparecem períodos mais curtos
    que a série; se não houver nenhum, devolve lista vazia.
    """
    por_eixo: dict[str, list[tuple[pd.Series, pd.Series, bool]]] = {}
    for traco in fig.data:
        if traco.x is None or traco.y is None or len(traco.x) == 0:
            continue
        x = pd.to_datetime(pd.Series(list(traco.x)))
        y = pd.to_numeric(pd.Series(list(traco.y)), errors="coerce")
        eixo = "yaxis" + (traco.yaxis or "y")[1:]
        por_eixo.setdefault(eixo, []).append((x, y, traco.type == "bar"))
    todos_x = pd.concat([x for itens in por_eixo.values() for x, _, _ in itens])
    primeiro, ultimo = todos_x.min(), todos_x.max()
    folga = max(pd.Timedelta(days=20), (ultimo - primeiro) * 0.01)
    tudo = {"xaxis.autorange": True, **{f"{eixo}.autorange": True for eixo in por_eixo}}
    opcoes = []
    for n in anos:
        inicio = ultimo - pd.DateOffset(years=n)
        if inicio <= primeiro:
            continue
        ajustes: dict = {
            "xaxis.range": [(inicio - pd.Timedelta(days=15)).date().isoformat(), (ultimo + folga).date().isoformat()]
        }
        for eixo, itens in por_eixo.items():
            visiveis = [y[x >= inicio].dropna() for x, y, _ in itens]
            valores = pd.concat(visiveis) if visiveis else pd.Series(dtype=float)
            if valores.empty:
                continue
            baixo, alto = float(valores.min()), float(valores.max())
            if any(barra for _, _, barra in itens):
                baixo, alto = min(baixo, 0.0), max(alto, 0.0)
            margem = ((alto - baixo) or 1.0) * 0.08
            ajustes[f"{eixo}.range"] = [baixo - margem, alto + margem]
        opcoes.append({"rotulo": f"{n} anos", "ajustes": ajustes})
    return [{"rotulo": "Tudo", "ajustes": tudo}, *opcoes] if opcoes else []
