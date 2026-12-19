"""Cartões da visão geral e frases de destaque, gerados em Python a partir do banco."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

import pandas as pd

from economia_brasil import dados, formato, metrics

VINHO = "#990F3D"


@dataclass(frozen=True)
class Cartao:
    id: str
    rotulo: str
    valor: str
    complemento: str
    variacao: str
    periodo: str
    fonte: str
    svg: str
    destino: str  # página do dashboard (hash)


def sparkline_svg(valores: list[float], largura: int = 132, altura: int = 34) -> str:
    """Mini-gráfico em SVG (linha e ponto final), calculado aqui para a página não precisar de JavaScript."""
    if len(valores) < 2:
        return ""
    minimo, maximo = min(valores), max(valores)
    amplitude = (maximo - minimo) or 1.0
    folga = 4
    passos = len(valores) - 1
    pontos = [
        (folga + (largura - 2 * folga) * i / passos, altura - folga - (altura - 2 * folga) * (v - minimo) / amplitude)
        for i, v in enumerate(valores)
    ]
    caminho = " ".join(f"{x:.1f},{y:.1f}" for x, y in pontos)
    x, y = pontos[-1]
    return (
        f'<svg viewBox="0 0 {largura} {altura}" width="{largura}" height="{altura}" '
        'aria-hidden="true" focusable="false">'
        f'<polyline points="{caminho}" fill="none" stroke="{VINHO}" stroke-width="1.8" stroke-linejoin="round"/>'
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="{VINHO}"/></svg>'
    )


def _ultimos(con: sqlite3.Connection, serie_id: str, n: int) -> list[float]:
    return dados.serie(con, serie_id)["valor"].tolist()[-n:]


def _ano_do_focus(con: sqlite3.Connection) -> int:
    return int(con.execute("SELECT MAX(data) FROM v_focus_atual").fetchone()[0][:4])


def ultima_alteracao(df: pd.DataFrame) -> str | None:
    """Data (ISO) em que a série passou ao valor atual, ou None se nunca mudou."""
    atual = df["valor"].iloc[-1]
    diferentes = df.index[df["valor"] != atual]
    if len(diferentes) == 0:
        return None
    return df["data"].iloc[diferentes[-1] + 1].date().isoformat()


def cartoes(con: sqlite3.Connection) -> list[Cartao]:
    """Os nove cartões da visão geral, na ordem em que aparecem."""
    fmt = formato
    lista: list[Cartao] = []

    r = metrics.resumo(con, "ipca_12m")
    lista.append(
        Cartao(
            "ipca", "IPCA", fmt.percentual(r.valor), "em 12 meses",
            f"{fmt.pontos(r.variacao_vs_anterior)} contra o mês anterior", fmt.mes_ano(r.data),
            "IBGE, via Banco Central", sparkline_svg(_ultimos(con, "ipca_12m", 36)), "precos-juros",
        )
    )  # fmt: skip

    r = metrics.resumo(con, "selic_meta")
    lista.append(
        Cartao(
            "selic", "Meta da Selic", fmt.percentual(r.valor), "ao ano",
            f"{fmt.pontos(r.variacao_vs_ano_anterior)} contra um ano antes", fmt.data_br(r.data),
            "Banco Central", sparkline_svg(_ultimos(con, "selic_meta", 750)), "precos-juros",
        )
    )  # fmt: skip

    r = metrics.resumo(con, "cambio_ptax")
    lista.append(
        Cartao(
            "dolar", "Dólar", f"R$ {fmt.numero(r.valor)}", "(PTAX, venda)",
            f"{fmt.numero(r.variacao_vs_ano_anterior, 2, sinal=True)} contra um ano antes", fmt.data_br(r.data),
            "Banco Central", sparkline_svg(_ultimos(con, "cambio_ptax", 500)), "externo-contas",
        )
    )  # fmt: skip

    r = metrics.resumo(con, "desocupacao_pnadc")
    lista.append(
        Cartao(
            "desocupacao", "Desocupação", fmt.percentual(r.valor, 1), "(PNAD Contínua)",
            f"{fmt.pontos(r.variacao_vs_ano_anterior, 1)} contra um ano antes", fmt.mes_ano(r.data),
            "IBGE, via Banco Central", sparkline_svg(_ultimos(con, "desocupacao_pnadc", 60)), "atividade-emprego",
        )
    )  # fmt: skip

    p = metrics.resumo_pib(con)
    acumulado = dados.pib(con)["acumulado_4_trimestres"].tolist()[-24:]
    lista.append(
        Cartao(
            "pib", "PIB", fmt.percentual(p.contra_trimestre_anterior, 1), "contra o trimestre anterior",
            f"{fmt.percentual(p.acumulado_4_trimestres, 1)} acumulado em 4 trimestres", fmt.trimestre(p.data),
            "IBGE", sparkline_svg(acumulado), "atividade-emprego",
        )
    )  # fmt: skip

    r = metrics.resumo(con, "divida_bruta_pib")
    lista.append(
        Cartao(
            "divida", "Dívida bruta", fmt.percentual(r.valor, 1), "do PIB",
            f"{fmt.pontos(r.variacao_vs_anterior, 1)} contra o mês anterior", fmt.mes_ano(r.data),
            "Banco Central", sparkline_svg(_ultimos(con, "divida_bruta_pib", 60)), "externo-contas",
        )
    )  # fmt: skip

    b = metrics.resumo_balanca(con)
    saldo_12m = dados.balanca(con)["saldo_12m"].dropna().tolist()[-36:]
    antes = b.saldo_12m_ano_anterior
    lista.append(
        Cartao(
            "balanca", "Balança comercial", f"US$ {fmt.numero(b.saldo_12m / 1e9, 1)} bi", "de saldo em 12 meses",
            f"US$ {fmt.numero(antes / 1e9, 1)} bi nos 12 meses anteriores" if antes is not None else "",
            fmt.mes_ano(b.data), "MDIC (Comex Stat)", sparkline_svg(saldo_12m), "externo-contas",
        )
    )  # fmt: skip

    r = metrics.resumo(con, "cnpjs_negativados")
    lista.append(
        Cartao(
            "cnpjs", "CNPJs negativados", fmt.abreviado(r.valor), "de empresas",
            f"{fmt.abreviado(r.variacao_vs_ano_anterior, 1)} contra um ano antes", fmt.mes_ano(r.data),
            "Serasa Experian", sparkline_svg(_ultimos(con, "cnpjs_negativados", 36)), "credito-empresas",
        )
    )  # fmt: skip

    ano = _ano_do_focus(con)
    foco = {(x.serie_id, x.ano): x for x in metrics.focus_atual(con)}[("focus_ipca", ano)]
    trajetoria = dados.trajetoria_focus(con, "focus_ipca", ano)["mediana"].tolist()[-250:]
    lista.append(
        Cartao(
            "focus", f"Focus: IPCA de {ano}", fmt.percentual(foco.mediana), "esperado pelo mercado",
            f"posição de {fmt.data_br(foco.data)}", f"para {ano}", "Banco Central (Boletim Focus)",
            sparkline_svg(trajetoria), "expectativa-realizado",
        )
    )  # fmt: skip
    return lista


def _variou(valor: float, subiu: str, caiu: str, igual: str = "ficou estável") -> str:
    return subiu if valor > 0 else caiu if valor < 0 else igual


def destaques(con: sqlite3.Connection) -> list[str]:
    """Frases-resumo geradas só com o que está nos dados (sem opinião)."""
    fmt = formato
    frases = []

    ipca = metrics.resumo(con, "ipca_12m")
    frases.append(
        f"O IPCA acumulado em 12 meses foi de {fmt.percentual(ipca.valor)} em {fmt.mes_ano(ipca.data)} "
        f"({fmt.percentual(ipca.anterior_valor)} em {fmt.mes_ano(ipca.anterior_data)})."
    )

    selic = dados.serie(con, "selic_meta")
    desde = ultima_alteracao(selic)
    complemento = f"; a meta atual vale desde {fmt.data_br(desde)}" if desde else ""
    frases.append(f"A meta da Selic está em {fmt.percentual(selic['valor'].iloc[-1])} ao ano{complemento}.")

    p = metrics.resumo_pib(con)
    trimestral = _variou(p.contra_trimestre_anterior, "cresceu", "caiu")
    anual = _variou(p.contra_mesmo_trimestre_ano_anterior, "cresceu", "caiu")
    frases.append(
        f"O PIB do {fmt.trimestre(p.data)} {trimestral} {fmt.percentual(abs(p.contra_trimestre_anterior), 1)} "
        f"contra o trimestre anterior e {anual} {fmt.percentual(abs(p.contra_mesmo_trimestre_ano_anterior), 1)} "
        f"contra o mesmo trimestre de {int(p.data[:4]) - 1}; em 4 trimestres, a variação é de "
        f"{fmt.percentual(p.acumulado_4_trimestres, 1)}."
    )

    ano = _ano_do_focus(con)
    projecoes = {(x.serie_id, x.ano): x for x in metrics.focus_atual(con)}
    ipca_foco, pib_foco = projecoes[("focus_ipca", ano)], projecoes[("focus_pib", ano)]
    frases.append(
        f"No Boletim Focus com posição de {fmt.data_br(ipca_foco.data)}, a mediana das projeções do mercado era de "
        f"{fmt.percentual(ipca_foco.mediana)} para o IPCA e {fmt.percentual(pib_foco.mediana)} para o PIB de {ano}."
    )

    completos = [
        x
        for x in metrics.expectativa_realizado(con, "focus_ipca")
        if x.realizado is not None and x.erro_inicio is not None
    ]
    if completos:
        u = completos[-1]
        frases.append(
            f"Em {u.ano}, o Focus esperava IPCA de {fmt.percentual(u.esperado_inicio)} no início do ano; "
            f"o resultado foi {fmt.percentual(u.realizado)} ({fmt.pontos(u.erro_inicio)} de erro)."
        )

    b = metrics.resumo_balanca(con)
    if b.saldo_12m_ano_anterior is not None:
        frases.append(
            f"A balança comercial acumula saldo de US$ {fmt.numero(b.saldo_12m / 1e9, 1)} bilhões em 12 meses até "
            f"{fmt.mes_ano(b.data)}, contra US$ {fmt.numero(b.saldo_12m_ano_anterior / 1e9, 1)} bilhões "
            "nos 12 meses anteriores."
        )

    pf, pj = metrics.resumo(con, "inadimplencia_pf"), metrics.resumo(con, "inadimplencia_pj")
    frases.append(
        f"Em {fmt.mes_ano(pf.data)}, a inadimplência da carteira de crédito foi de {fmt.percentual(pf.valor)} para "
        f"pessoas físicas e {fmt.percentual(pj.valor)} para pessoas jurídicas."
    )

    cnpj = metrics.resumo(con, "cnpjs_negativados")
    frases.append(
        f"Segundo a Serasa Experian, havia {fmt.abreviado(cnpj.valor)} de CNPJs negativados "
        f"em {fmt.mes_ano(cnpj.data)}."
    )
    return frases
