import json
import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from economia_brasil import banco, build, cartoes, cli, config, formato, tabelas
from sintetico import gerar


@pytest.fixture(scope="module")
def raiz(tmp_path_factory) -> Path:
    destino = tmp_path_factory.mktemp("dados")
    gerar(destino)
    return destino


# ---------- formatação em português ----------
def test_numero_em_portugues():
    assert formato.numero(12345.678) == "12.345,68"
    assert formato.numero(0.5, 1) == "0,5"
    assert formato.numero(-0.25) == "\u22120,25"
    assert formato.numero(-0.001) == "0,00"  # arredonda para zero sem sinal
    assert formato.numero(0.19, 2, sinal=True) == "+0,19"
    assert formato.numero(0.0, 2, sinal=True) == "0,00"
    assert formato.pontos(-1.25) == "\u22121,25 p.p."
    assert formato.percentual(4.8199) == "4,82%"


def test_abreviado_datas_e_posicao():
    assert formato.abreviado(9_477_316) == "9,48 milhões"
    assert formato.abreviado(820_292, 1) == "820,3 mil"
    assert formato.abreviado(950, 1) == "950"
    assert formato.mes_ano("2026-11-01") == "novembro de 2026"
    assert formato.mes_abreviado("2026-03-01") == "mar/2026"
    assert formato.data_br("2026-12-11") == "11/12/2026"
    assert formato.trimestre("2026-07-01") == "3º trimestre de 2026"
    assert [formato.posicao(a, b) for a, b in ((5, 4), (3, 4), (4.001, 4.0))] == ["acima de", "abaixo de", "igual a"]


# ---------- tabelas e CSV ----------
def test_juntar_formatar_e_csv():
    a = pd.DataFrame({"data": pd.to_datetime(["2026-01-01", "2026-02-01"]), "valor": [1.5, 2.5]})
    b = pd.DataFrame({"data": pd.to_datetime(["2026-02-01", "2026-03-01"]), "valor": [10.0, 20.0]})
    junto = tabelas.juntar({"A": a, "B": b})
    assert list(junto.columns) == ["data", "A", "B"] and len(junto) == 3
    t = tabelas.formatar(junto, {"A": 1, "B": 0}, "mes")
    assert t["colunas"] == ["Período", "A", "B"] and t["total"] == 3
    assert t["linhas"][0] == ["03/2026", "-", "20"] and t["linhas"][-1] == ["01/2026", "1,5", "-"]  # recentes primeiro
    assert tabelas.csv(junto).splitlines()[:2] == ["data,A,B", "2026-01-01,1.5,"]
    assert tabelas.dado_ate(junto, "mes") == "março de 2026"
    assert tabelas.dado_ate(junto, "dia") == "01/03/2026"


def test_tabela_limita_as_linhas_visiveis():
    df = pd.DataFrame({"data": pd.date_range("2020-01-01", periods=100, freq="MS"), "v": range(100)})
    t = tabelas.formatar(df, {"v": 0}, "mes")
    assert len(t["linhas"]) == tabelas.LINHAS_VISIVEIS and t["total"] == 100


def test_formatar_trimestre_e_ano():
    df = pd.DataFrame({"data": pd.to_datetime(["2026-07-01"]), "v": [1.0]})
    assert tabelas.formatar(df, {"v": 1}, "trimestre")["linhas"][0][0] == "3º tri 2026"
    anos = pd.DataFrame({"ano": [2025], "v": [1.0]})
    assert tabelas.formatar(anos, {"v": 1}, "ano", coluna_data="ano")["linhas"][0][0] == "2025"


# ---------- cartões e frases ----------
def test_sparkline_svg():
    svg = cartoes.sparkline_svg([1, 2, 3, 2])
    assert svg.startswith("<svg") and "<polyline" in svg and "<circle" in svg and 'aria-hidden="true"' in svg
    assert cartoes.sparkline_svg([1]) == ""
    assert "nan" not in cartoes.sparkline_svg([5, 5, 5]).lower()  # série constante não divide por zero


def test_ultima_alteracao():
    df = pd.DataFrame(
        {"data": pd.to_datetime(["2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01"]), "valor": [1, 2, 2, 2]}
    )
    assert cartoes.ultima_alteracao(df) == "2026-02-01"
    assert cartoes.ultima_alteracao(df.assign(valor=1)) is None


def test_cartoes_e_destaques(raiz):
    con = banco.construir(raiz)
    lista = cartoes.cartoes(con)
    assert [c.id for c in lista] == [
        "ipca",
        "selic",
        "dolar",
        "desocupacao",
        "pib",
        "divida",
        "balanca",
        "cnpjs",
        "focus",
    ]
    assert all(c.valor and c.periodo and c.fonte and c.destino for c in lista)
    assert lista[0].periodo == "novembro de 2026" and lista[1].periodo == "15/12/2026"
    frases = cartoes.destaques(con)
    assert len(frases) == 8 and all(f.endswith(".") for f in frases)
    texto = " ".join(frases)
    assert (
        "novembro de 2026" in texto
        and "Boletim Focus com posição de 11/12/2026" in texto
        and "Serasa Experian" in texto
    )
    assert not re.search(r"\d\.\d", texto)  # nenhum número com ponto decimal


# ---------- página ----------
@pytest.fixture(scope="module")
def html(raiz) -> str:
    destino = build.escrever(raiz / "site" / "index.html", raiz=raiz, hoje=date(2026, 12, 16), incluir_plotly=False)
    return destino.read_text(encoding="utf-8")


def test_pagina_tem_as_sete_paginas_e_a_navegacao(html):
    for id_, _ in build.conteudo.PAGINAS:
        assert f'id="{id_}"' in html and f'href="#{id_}"' in html
    assert html.count('class="pagina') == 7 and 'lang="pt-BR"' in html


def test_dados_embutidos_sao_json_valido(html):
    bruto = re.search(r'<script type="application/json" id="dados">(.*?)</script>', html, re.S).group(1)
    dados = json.loads(bruto)
    assert set(dados) == {"figuras", "faixas", "tabelas", "csv"}
    assert (
        "ipca" in dados["figuras"]
        and "focus_ipca_anos" in dados["tabelas"]
        and dados["csv"]["selic"].startswith("data,")
    )
    assert "<" not in bruto  # nada que feche a tag <script> antes da hora


def test_pagina_offline_e_sem_recursos_externos(html):
    externos = set(re.findall(r'(?:src|href)="(https?://[^"]+)"', html))
    assert externos == {build.conteudo.GITHUB}
    assert "@font-face" in html and "font/woff2;base64" in html
    assert "googleapis" not in html and "cdn." not in html


def test_blocos_trazem_fonte_data_e_notas_de_cautela(html):
    assert html.count('class="bloco"') >= 11 + 8
    assert "Dado até novembro de 2026" in html  # IPCA
    assert "difere do informe mensal preliminar" in html  # balança
    assert html.count("exportado do site da empresa") == 3  # os três blocos da Serasa
    assert "Dados coletados em 16/12/2026" in html  # sem logs de coleta, usa a data da montagem


def test_data_da_coleta_vem_dos_logs(raiz):
    (raiz / "data").mkdir(exist_ok=True)
    (raiz / "data" / "coleta_log.csv").write_text(
        "coletado_em,serie_id,linhas,primeira_data,ultima_data,status,mensagem\n"
        "2026-12-14T10:00:00+00:00,ipca_12m,10,a,b,ok,\n2026-12-15T10:00:00+00:00,selic_meta,10,a,b,erro,x\n",
        encoding="utf-8",
    )
    assert build.ultimas_coletas(raiz) == {"ipca_12m": "2026-12-14"}  # só coletas bem-sucedidas
    (raiz / "data" / "coleta_log.csv").unlink()


def test_cli_build_barra_dados_invalidos(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli.armazenamento.config, "RAIZ", tmp_path)
    assert cli.main(["build", "--saida", str(tmp_path / "x.html")]) == 1
    assert "Corrija os dados" in capsys.readouterr().err


def test_cli_build_gera_o_arquivo(raiz, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "RAIZ", raiz)
    monkeypatch.setattr(cli.armazenamento, "validar", lambda: cli.armazenamento.Relatorio())
    original = build.escrever
    monkeypatch.setattr(build, "escrever", lambda destino, **kw: original(destino, raiz=raiz, **kw))
    destino = tmp_path / "saida" / "index.html"
    assert cli.main(["build", "--saida", str(destino), "--sem-plotly"]) == 0
    assert destino.exists() and "Dashboard gerado em" in capsys.readouterr().out
