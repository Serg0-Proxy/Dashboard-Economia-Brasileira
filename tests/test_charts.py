from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from economia_brasil import banco, catalogo, charts, dados

RAIZ = Path(__file__).resolve().parents[1]


def _serie(valores, inicio="2024-01-01", freq="MS"):
    datas = pd.date_range(inicio, periods=len(valores), freq=freq)
    return pd.DataFrame({"data": datas, "valor": valores})


def test_linha_destaca_o_ultimo_ponto_e_usa_virgula_decimal():
    fig = charts.linha(_serie([1.0, 2.0, 3.5]), "Teste", "%")
    assert fig.layout.separators == ",."
    assert fig.data[0].line.color == charts.VINHO and list(fig.data[0].y) == [1.0, 2.0, 3.5]
    assert fig.data[1].text == ("3,50%",)
    assert fig.layout.yaxis.ticksuffix == "%" and fig.layout.paper_bgcolor == "rgba(0,0,0,0)"


def test_linha_em_degrau():
    assert charts.linha(_serie([1, 2]), "x", degrau=True).data[0].line.shape == "hv"


def test_linhas_com_varias_series():
    fig = charts.linhas([("A", _serie([1, 2]), charts.VINHO), ("B", _serie([2, 3]), charts.PETROLEO)], "%")
    assert [t.name for t in fig.data] == ["A", "B"] and fig.layout.showlegend


def test_ipca_com_e_sem_barras_mensais():
    com = charts.ipca(_serie([0.5, 0.4]), _serie([4.5, 4.6]))
    sem = charts.ipca(None, _serie([4.5, 4.6]))
    assert [t.type for t in com.data] == ["bar", "scatter", "scatter"]
    assert [t.type for t in sem.data] == ["scatter", "scatter"]


def test_pib_pinta_de_vinho_so_os_trimestres_negativos():
    df = pd.DataFrame({
        "data": pd.date_range("2026-01-01", periods=3, freq="QS"),
        "contra_trimestre_anterior": [0.5, -0.4, 0.2],
        "acumulado_4_trimestres": [2.0, 2.1, 2.2],
    })  # fmt: skip
    barras = charts.pib(df).data[0]
    assert list(barras.marker.color) == [charts.CINZA, charts.VINHO, charts.CINZA]


def test_balanca_tem_dois_paineis():
    df = pd.DataFrame({"data": pd.date_range("2025-01-01", periods=14, freq="MS"), "saldo": [5.0] * 14})
    df["saldo_12m"] = df["saldo"].rolling(12).sum()
    fig = charts.balanca(df)
    assert [t.type for t in fig.data] == ["scatter", "bar"] and len(fig.data[0].x) == 3
    assert fig.layout.yaxis.ticksuffix == " bi"


def test_focus_expectativa_sempre_tracejada_e_realizado_solido():
    traj = pd.DataFrame({"data": pd.date_range("2025-01-01", periods=5), "mediana": [4.0, 4.1, 4.2, 4.3, 4.4]})
    fig = charts.focus_trajetoria(traj, 4.26, 2025, "%")
    esperado, realizado = fig.data
    assert esperado.line.dash == "dash" and realizado.line.dash is None
    assert realizado.line.color == charts.VINHO and list(realizado.y) == [4.26, 4.26]
    assert len(charts.focus_trajetoria(traj, None, 2026).data) == 1  # ano em andamento: sem realizado


def test_focus_anos_e_erros():
    df = pd.DataFrame({
        "ano": [2024, 2025], "esperado_inicio": [3.9, 4.99], "esperado_fim": [4.89, 4.31],
        "realizado": [4.83, 4.26], "erro_inicio": [0.93, -0.73], "erro_fim": [-0.06, -0.05],
    })  # fmt: skip
    anos = charts.focus_anos(df, "%")
    assert [t.line.dash for t in anos.data] == ["dash", "dot", None]
    erros = charts.focus_erros(df, " p.p.")
    assert erros.layout.barmode == "group" and [t.name for t in erros.data][0].startswith("Erro")


def test_sparkline_sem_eixos_e_recorta_os_ultimos_pontos():
    fig = charts.sparkline(_serie(list(range(100))), ultimos=12)
    assert len(fig.data[0].x) == 12 and fig.layout.xaxis.visible is False and fig.layout.yaxis.visible is False


def test_serie_vazia_da_erro_claro():
    vazio = pd.DataFrame({"data": pd.to_datetime([]), "valor": []})
    with pytest.raises(ValueError, match="sem dados para o gráfico de Teste"):
        charts.linha(vazio, "Teste")
    with pytest.raises(ValueError, match="sem dados"):
        charts.ipca(None, vazio)


def test_dados_devolvem_tabelas_do_pandas(tmp_path: Path):
    destino = tmp_path / "data" / "series"
    destino.mkdir(parents=True)
    (destino / "pib_trimestral.csv").write_text(
        "data,variavel,valor\n2026-07-01,6561,1.1\n2026-07-01,6562,2.0\n2026-07-01,6564,-0.4\n", encoding="utf-8"
    )
    (destino / "balanca_saldo.csv").write_text(
        "data,exportacao,importacao,saldo\n"
        + "".join(f"2025-{m:02d}-01,3000000000,2000000000,1000000000\n" for m in range(1, 13)),
        encoding="utf-8",
    )
    con = banco.construir(
        tmp_path, series=[s for s in catalogo.carregar() if s.id in {"pib_trimestral", "balanca_saldo"}]
    )
    p = dados.pib(con)
    assert list(p.columns) == ["data", "contra_mesmo_trimestre", "acumulado_4_trimestres", "contra_trimestre_anterior"]
    assert p.iloc[0]["contra_trimestre_anterior"] == -0.4
    b = dados.balanca(con)
    assert b["saldo"].iloc[0] == 1.0 and b["saldo_12m"].iloc[-1] == 12.0 and b["saldo_12m"].isna().sum() == 11


NECESSARIOS = [s.id for s in catalogo.carregar() if s.coleta == "api"] + [
    s.id for s in catalogo.carregar() if s.coleta == "semimanual"
]


def _tem_todos_os_dados() -> bool:
    for s in catalogo.carregar():
        arq = RAIZ / "data" / ("manual" if s.coleta == "semimanual" else "series") / f"{s.id}.csv"
        if not arq.exists() or arq.stat().st_size == 0:
            return False
    return True


@pytest.mark.skipif(not _tem_todos_os_dados(), reason="CSVs coletados não estão completos em data/")
def test_todos_os_graficos_com_dados_reais():
    con = banco.construir(RAIZ)
    figuras = charts.todos(con, date.today().year)
    for chave in ("ipca", "selic", "pib", "balanca", "inadimplencia", "focus_ipca_anos", "focus_cambio_erros"):
        assert chave in figuras
    trajetorias = [k for k in figuras if "_traj_" in k]
    assert len(trajetorias) >= 4 * charts.ANOS_TRAJETORIA
