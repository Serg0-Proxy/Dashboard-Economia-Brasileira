import sqlite3
from datetime import date
from pathlib import Path

import pytest

from economia_brasil import banco, catalogo, cli, metrics

FOCO = (
    "data",
    "ano_referencia",
    "mediana",
    "media",
    "desvio_padrao",
    "minimo",
    "maximo",
    "respondentes",
    "base_calculo",
)


def _csv(raiz: Path, id_: str, colunas, linhas, pasta="series"):
    destino = raiz / "data" / pasta / f"{id_}.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(
        "\n".join([",".join(colunas), *[",".join(map(str, x)) for x in linhas]]) + "\n", encoding="utf-8"
    )


def _focus(raiz: Path, id_: str, registros):
    """registros: (data, ano_referencia, base_calculo, mediana)"""
    _csv(raiz, id_, FOCO, [(d, a, m, m, 0.1, "", "", 100, b) for d, a, b, m in registros])


def _con(raiz: Path) -> sqlite3.Connection:
    ids = {
        "focus_ipca",
        "focus_selic",
        "focus_cambio",
        "focus_pib",
        "ipca_12m",
        "ipca_mensal",
        "selic_meta",
        "cambio_ptax",
        "pib_trimestral",
    }
    return banco.construir(raiz, series=[s for s in catalogo.carregar() if s.id in ids])


def _linhas(con, serie_id):
    return {x.ano: x for x in metrics.expectativa_realizado(con, serie_id)}


# ---------- funções puras ----------
def test_variacao_pct():
    assert metrics.variacao_pct(110, 100) == pytest.approx(10.0)
    assert metrics.variacao_pct(5, 0) is None


def test_composto_12m():
    assert metrics.composto_12m([1.0] * 12) == pytest.approx(12.682503, abs=1e-5)
    with pytest.raises(ValueError, match="12 variações"):
        metrics.composto_12m([1.0] * 11)


def _meses(inicio_ano: int, n: int):
    return [date(inicio_ano + i // 12, i % 12 + 1, 1).isoformat() for i in range(n)]


def test_conferir_ipca_sem_e_com_divergencia(tmp_path: Path):
    meses = _meses(2024, 24)
    _csv(tmp_path, "ipca_mensal", ("data", "valor"), [(m, 0.5) for m in meses])
    publicado = [(m, round(metrics.composto_12m([0.5] * 12), 2)) for m in meses[11:]]
    _csv(tmp_path, "ipca_12m", ("data", "valor"), publicado)
    comparados, div = metrics.conferir_ipca(_con(tmp_path))
    assert (comparados, div) == (13, [])
    publicado[3] = (publicado[3][0], 9.99)
    _csv(tmp_path, "ipca_12m", ("data", "valor"), publicado)
    comparados, div = metrics.conferir_ipca(_con(tmp_path))
    assert comparados == 13 and [d.data for d in div] == [publicado[3][0]]
    assert div[0].diferenca == pytest.approx(metrics.composto_12m([0.5] * 12) - 9.99)


def test_resumo_valor_anterior_e_um_ano_antes(tmp_path: Path):
    _csv(
        tmp_path,
        "selic_meta",
        ("data", "valor"),
        [("2025-12-10", 15.0), ("2025-12-30", 14.9), ("2026-12-14", 13.75), ("2026-12-15", 13.5)],
    )
    r = metrics.resumo(_con(tmp_path), "selic_meta")
    assert (r.data, r.valor, r.anterior_data, r.anterior_valor) == ("2026-12-15", 13.5, "2026-12-14", 13.75)
    assert (r.ano_anterior_data, r.ano_anterior_valor) == ("2025-12-10", 15.0)  # último dado até 15/12/2025
    assert r.variacao_vs_anterior == pytest.approx(-0.25) and r.variacao_vs_ano_anterior == pytest.approx(-1.5)
    assert metrics.resumo(_con(tmp_path), "ipca_12m") is None


def test_resumo_sem_dado_de_um_ano_antes(tmp_path: Path):
    _csv(tmp_path, "selic_meta", ("data", "valor"), [("2026-12-15", 13.5)])
    r = metrics.resumo(_con(tmp_path), "selic_meta")
    assert r.anterior_valor is None and r.ano_anterior_valor is None and r.variacao_vs_ano_anterior is None


# ---------- expectativa x realizado ----------
def test_ipca_usa_base_0_e_snapshots_de_inicio_e_fim(tmp_path: Path):
    _focus(tmp_path, "focus_ipca", [
        ("2023-12-27", 2024, 0, 3.9), ("2023-12-28", 2024, 0, 4.0), ("2023-12-28", 2024, 1, 9.9),
        ("2024-01-02", 2024, 0, 4.1), ("2024-12-27", 2024, 0, 4.8), ("2024-12-30", 2024, 0, 4.9),
        ("2025-01-02", 2024, 0, 7.7),
        ("2024-12-30", 2025, 0, 4.0), ("2025-02-03", 2025, 0, 4.2),
    ])  # fmt: skip
    _csv(tmp_path, "ipca_12m", ("data", "valor"), [("2024-11-01", 4.87), ("2024-12-01", 4.83)])
    x = _linhas(_con(tmp_path), "focus_ipca")
    a24 = x[2024]
    assert (a24.data_inicio, a24.esperado_inicio, a24.data_fim, a24.esperado_fim) == (
        "2023-12-28",
        4.0,
        "2024-12-30",
        4.9,
    )
    assert a24.realizado == 4.83 and a24.erro_inicio == pytest.approx(0.83) and a24.erro_fim == pytest.approx(-0.07)
    assert x[2025].realizado is None and x[2025].erro_fim is None and x[2025].esperado_fim == 4.2


def test_selic_realizado_so_em_ano_completo(tmp_path: Path):
    _focus(
        tmp_path,
        "focus_selic",
        [("2023-12-29", 2024, 0, 9.0), ("2024-12-30", 2024, 0, 12.0), ("2025-03-03", 2025, 0, 15.0)],
    )
    _csv(
        tmp_path, "selic_meta", ("data", "valor"), [("2024-12-30", 12.25), ("2024-12-31", 12.25), ("2025-06-15", 14.75)]
    )
    x = _linhas(_con(tmp_path), "focus_selic")
    assert x[2024].realizado == 12.25 and x[2024].erro_fim == pytest.approx(0.25)
    assert x[2025].realizado is None


def test_cambio_ultimo_dia_ate_2020_e_media_de_dezembro_depois(tmp_path: Path):
    _focus(
        tmp_path,
        "focus_cambio",
        [(f"{a}-12-20", a, 0, 5.0) for a in (2019, 2022, 2023)] + [("2024-12-20", 2024, 0, 5.0)],
    )
    ptax = [
        ("2019-12-02", 4.0),
        ("2019-12-30", 4.1),
        ("2022-12-01", 5.0),
        ("2022-12-30", 5.4),
        ("2023-12-01", 4.8),
        ("2023-12-15", 4.9),
    ]
    _csv(tmp_path, "cambio_ptax", ("data", "valor"), ptax)
    x = _linhas(_con(tmp_path), "focus_cambio")
    assert x[2019].realizado == 4.1  # último dia útil
    assert x[2022].realizado == pytest.approx(5.2)  # média de dezembro
    assert x[2023].realizado is None  # dezembro incompleto
    assert x[2024].realizado is None  # sem PTAX


def test_pib_usa_acumulado_em_4_trimestres_do_4o_trimestre(tmp_path: Path):
    _focus(tmp_path, "focus_pib", [("2024-12-20", 2024, 0, 3.5), ("2025-12-20", 2025, 0, 2.0)])
    _csv(tmp_path, "pib_trimestral", ("data", "variavel", "valor"), [
        ("2024-07-01", 6562, 3.1), ("2024-10-01", 6561, 3.6), ("2024-10-01", 6562, 3.4), ("2024-10-01", 6564, 0.1),
        ("2025-07-01", 6562, 2.2),
    ])  # fmt: skip
    x = _linhas(_con(tmp_path), "focus_pib")
    assert x[2024].realizado == 3.4 and x[2024].erro_fim == pytest.approx(-0.1)
    assert x[2025].realizado is None


def test_expectativa_realizado_sem_filtro_e_ano_futuro_fora(tmp_path: Path):
    _focus(tmp_path, "focus_ipca", [("2024-12-30", 2024, 0, 4.9), ("2024-12-30", 2027, 0, 3.5)])
    _focus(tmp_path, "focus_selic", [("2024-12-30", 2024, 0, 12.0)])
    con = _con(tmp_path)
    todos = metrics.expectativa_realizado(con)
    assert {(x.serie_id, x.ano) for x in todos} == {("focus_ipca", 2024), ("focus_selic", 2024)}


# ---------- CLI ----------
def test_cli_focus_e_conferir(tmp_path: Path, monkeypatch, capsys):
    _focus(tmp_path, "focus_ipca", [("2023-12-28", 2024, 0, 4.0), ("2024-12-30", 2024, 0, 4.9)])
    _csv(tmp_path, "ipca_12m", ("data", "valor"), [("2024-12-01", 4.83)])
    meses = _meses(2024, 12)
    _csv(tmp_path, "ipca_mensal", ("data", "valor"), [(m, 0.4) for m in meses])
    original = banco.construir
    monkeypatch.setattr(banco, "construir", lambda **kw: original(tmp_path, series=catalogo.carregar()))
    assert cli.main(["focus", "ipca"]) == 0
    saida = capsys.readouterr().out
    assert "esperado (início)" in saida and "2024" in saida and "4.83" in saida and "0.83" in saida
    assert cli.main(["conferir"]) == 1  # 12 x 0,4% compõe ~4,9%, não 4,83
    assert "publicado 4.83" in capsys.readouterr().err
    assert cli.main(["focus", "ipca", "--desde", "2030"]) == 0


# ---------- dados reais (rodam só se os CSVs coletados existirem no repositório) ----------
RAIZ = Path(__file__).resolve().parents[1]
NECESSARIOS = ["focus_ipca", "focus_selic", "focus_cambio", "ipca_12m", "selic_meta", "cambio_ptax"]
TEM_DADOS = all(
    (RAIZ / "data" / "series" / f"{i}.csv").exists() and (RAIZ / "data" / "series" / f"{i}.csv").stat().st_size > 0
    for i in NECESSARIOS
)


@pytest.mark.skipif(not TEM_DADOS, reason="CSVs coletados não estão em data/series")
def test_dados_reais_ipca_selic_e_cambio_de_2025():
    con = banco.construir(RAIZ, series=[s for s in catalogo.carregar() if s.id in NECESSARIOS])
    ipca = _linhas(con, "focus_ipca")[2025]
    assert ipca.realizado == pytest.approx(4.26) and ipca.esperado_fim == pytest.approx(4.31, abs=0.01)
    assert ipca.esperado_inicio == pytest.approx(5.0, abs=0.05) and ipca.erro_inicio < -0.6
    selic = _linhas(con, "focus_selic")[2025]
    assert selic.realizado == 15.0 and selic.esperado_fim == 15.0
    cambio = _linhas(con, "focus_cambio")[2025]
    assert cambio.realizado == pytest.approx(5.45, abs=0.02) and abs(cambio.erro_fim) < 0.02
    assert _linhas(con, "focus_ipca")[2026].realizado is None


# ---------- resumos do PIB, da balança e do Focus atual ----------
def test_resumo_pib_e_balanca(tmp_path: Path):
    _csv(tmp_path, "pib_trimestral", ("data", "variavel", "valor"), [
        ("2026-04-01", 6564, 0.3), ("2026-07-01", 6561, 1.1), ("2026-07-01", 6562, 2.0), ("2026-07-01", 6564, -0.4),
    ])  # fmt: skip
    meses = _meses(2024, 25)
    _csv(
        tmp_path,
        "balanca_saldo",
        ("data", "exportacao", "importacao", "saldo"),
        [(m, 30, 20, 10 + i) for i, m in enumerate(meses)],
    )
    ids = {"pib_trimestral", "balanca_saldo"}
    con = banco.construir(tmp_path, series=[s for s in catalogo.carregar() if s.id in ids])
    assert metrics.resumo_pib(con) == metrics.ResumoPib("2026-07-01", -0.4, 1.1, 2.0)
    b = metrics.resumo_balanca(con)
    assert (b.data, b.saldo) == (meses[-1], 34)
    assert b.saldo_12m == sum(range(23, 35)) and b.saldo_12m_ano_anterior == sum(range(11, 23))


def test_resumos_vazios_e_balanca_curta(tmp_path: Path):
    con = banco.construir(
        tmp_path, series=[s for s in catalogo.carregar() if s.id in {"pib_trimestral", "balanca_saldo"}]
    )
    assert metrics.resumo_pib(con) is None and metrics.resumo_balanca(con) is None
    _csv(tmp_path, "balanca_saldo", ("data", "exportacao", "importacao", "saldo"), [("2026-01-01", 3, 2, 1)])
    b = metrics.resumo_balanca(
        banco.construir(tmp_path, series=[s for s in catalogo.carregar() if s.id == "balanca_saldo"])
    )
    assert b.saldo_12m is None and b.saldo_12m_ano_anterior is None


def test_focus_atual_usa_o_ultimo_dia_e_base_0(tmp_path: Path):
    _focus(tmp_path, "focus_ipca", [
        ("2026-12-10", 2026, 0, 5.1), ("2026-12-11", 2026, 0, 5.2), ("2026-12-11", 2027, 0, 5.3),
        ("2026-12-11", 2026, 1, 9.9), ("2026-12-11", 2025, 0, 4.0),
    ])  # fmt: skip
    con = _con(tmp_path)
    assert [(x.ano, x.mediana) for x in metrics.focus_atual(con)] == [(2025, 4.0), (2026, 5.2), (2027, 5.3)]
    assert [x.ano for x in metrics.focus_atual(con, a_partir_de=2026)] == [2026, 2027]


def test_cli_resumo(tmp_path: Path, monkeypatch, capsys):
    _csv(tmp_path, "selic_meta", ("data", "valor"), [("2025-12-10", 15.0), ("2026-12-15", 13.75)])
    _focus(tmp_path, "focus_selic", [(f"{date.today().year}-01-05", date.today().year, 0, 12.0)])
    original = banco.construir
    monkeypatch.setattr(banco, "construir", lambda **kw: original(tmp_path, series=catalogo.carregar()))
    assert cli.main(["resumo"]) == 0
    saida = capsys.readouterr().out
    assert "selic_meta" in saida and "13.75" in saida and "-1.25" in saida and "focus_selic" in saida
