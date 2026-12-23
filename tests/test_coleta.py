import csv
from datetime import date
from pathlib import Path

import pytest
import requests

from economia_brasil import catalogo, cli
from economia_brasil.coleta import comexstat, executar, http, olinda, sgs, sidra
from economia_brasil.coleta.http import ErroColeta, ErroNaoEncontrado


# ---------- http ----------
class RespostaFalsa:
    def __init__(self, status=200, corpo=None, json_invalido=False):
        self.status_code = status
        self._corpo = corpo
        self._invalido = json_invalido

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        if self._invalido:
            raise ValueError("json inválido")
        return self._corpo


class SessaoFalsa:
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas = 0

    def get(self, url, **kw):
        self.chamadas += 1
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def post(self, url, json=None, **kw):
        self.corpos = [*getattr(self, "corpos", []), json]
        return self.get(url)


def test_http_tenta_de_novo_em_erro_de_conexao():
    sessao = SessaoFalsa(requests.ConnectionError(), requests.Timeout(), RespostaFalsa(corpo=[1]))
    assert http.obter_json("u", sessao=sessao, espera=0) == [1]
    assert sessao.chamadas == 3


def test_http_desiste_depois_das_tentativas():
    sessao = SessaoFalsa(RespostaFalsa(503), RespostaFalsa(503), RespostaFalsa(503))
    with pytest.raises(ErroColeta, match="3 tentativas"):
        http.obter_json("u", sessao=sessao, espera=0, tentativas=3)


def test_http_404_falha_sem_repetir():
    sessao = SessaoFalsa(RespostaFalsa(404))
    with pytest.raises(ErroNaoEncontrado):
        http.obter_json("u", sessao=sessao, espera=0)
    assert sessao.chamadas == 1


def test_http_json_invalido():
    with pytest.raises(ErroColeta):
        http.obter_json("u", sessao=SessaoFalsa(RespostaFalsa(json_invalido=True)), espera=0)


# ---------- sgs ----------
def test_janelas_sao_contiguas_e_sem_sobreposicao():
    js = sgs.janelas(date(2000, 1, 1), date(2026, 12, 13))
    assert js[0][0] == date(2000, 1, 1) and js[-1][1] == date(2026, 12, 13)
    assert len(js) == 3
    for (_, fim), (ini, _) in zip(js, js[1:], strict=False):
        assert (ini - fim).days == 1
    assert all((f.year - i.year) <= 10 for i, f in js)


def test_sgs_ultimo_usa_janela_recente_e_devolve_o_ultimo_ponto():
    urls = []

    def obter(url):
        urls.append(url)
        return [{"data": "01/11/2026", "valor": "0.1"}, {"data": "01/12/2026", "valor": "0.2"}]

    assert sgs.ultimo("433", obter=obter, hoje=date(2026, 12, 13)) == {"data": "2026-12-01", "valor": "0.2"}
    assert "ultimos" not in urls[0] and "dataFinal=13/12/2026" in urls[0]
    with pytest.raises(ErroColeta, match="nenhuma janela"):
        sgs.ultimo("433", obter=lambda u: [], hoje=date(2026, 12, 13))


def test_janelas_com_29_de_fevereiro():
    js = sgs.janelas(date(2000, 2, 29), date(2025, 1, 1))
    assert js[0][0] == date(2000, 2, 29) and js[-1][1] == date(2025, 1, 1)


def test_sgs_buscar_converte_ordena_e_deduplica():
    respostas = {
        "2000": [{"data": "01/02/2000", "valor": "0.7"}, {"data": "01/01/2000", "valor": "0.6"}],
        "2010": [{"data": "01/02/2000", "valor": "0.7"}, {"data": "01/03/2010", "valor": ""}],
        "2020": [{"data": "01/06/2020", "valor": "0.26"}],
    }

    def obter(url):
        ini = url.split("dataInicial=")[1][6:10]
        return respostas[ini]

    r = sgs.buscar("433", date(2000, 1, 1), date(2022, 1, 1), obter=obter)
    assert r == [
        {"data": "2000-01-01", "valor": "0.6"},
        {"data": "2000-02-01", "valor": "0.7"},
        {"data": "2020-06-01", "valor": "0.26"},
    ]


def test_sgs_formato_inesperado():
    with pytest.raises(ErroColeta):
        sgs.buscar("433", date(2020, 1, 1), date(2020, 12, 1), obter=lambda u: {"erro": "x"})
    with pytest.raises(ErroColeta):
        sgs.buscar("433", date(2020, 1, 1), date(2020, 12, 1), obter=lambda u: [{"data": "2020-01-01", "valor": "1"}])


# ---------- olinda ----------
def _linha(dia, mediana="4.5"):
    return {
        "Indicador": "IPCA", "Data": dia, "DataReferencia": "2026", "Media": 4.6, "Mediana": mediana,
        "DesvioPadrao": 0.3, "Minimo": 3.9, "Maximo": 5.1, "numeroRespondentes": 120, "baseCalculo": 0,
    }  # fmt: skip


def test_olinda_pagina_ate_acabar():
    paginas = [{"value": [_linha("2026-01-01"), _linha("2026-01-02")]}, {"value": [_linha("2026-01-03")]}]
    urls = []

    def obter(url):
        urls.append(url)
        return paginas.pop(0)

    r = olinda.buscar("ExpectativasMercadoAnuais", "IPCA", date(2026, 1, 1), obter=obter, topo=2)
    assert [x["data"] for x in r] == ["2026-01-01", "2026-01-02", "2026-01-03"]
    assert "&$skip=0" in urls[0] and "&$skip=2" in urls[1]
    assert "Indicador%20eq%20%27IPCA%27" in urls[0]
    assert r[0]["respondentes"] == "120" and r[0]["base_calculo"] == "0"


def test_olinda_campos_ausentes_e_resposta_invalida():
    with pytest.raises(ErroColeta, match="ausentes"):
        olinda.buscar("E", "IPCA", date(2026, 1, 1), obter=lambda u: {"value": [{"Data": "2026-01-01"}]})
    with pytest.raises(ErroColeta, match="value"):
        olinda.buscar("E", "IPCA", date(2026, 1, 1), obter=lambda u: [])


# ---------- executar ----------
def _serie(id_, sistema="sgs", codigo="432", coleta="api", inicio=""):
    base = catalogo.carregar()[0]
    from dataclasses import replace

    return replace(base, id=id_, sistema=sistema, codigo=codigo, coleta=coleta, inicio=inicio)


def _sgs_falso(url):
    return [{"data": "02/01/2024", "valor": "11.75"}, {"data": "03/01/2024", "valor": "11.75"}]


def test_coletar_grava_csv_e_log(tmp_path: Path):
    res = executar.coletar(
        ["selic_meta"], raiz=tmp_path, series=[_serie("selic_meta")], obter=_sgs_falso,
        inicio=date(2024, 1, 1), fim=date(2024, 1, 31),
    )  # fmt: skip
    assert [(r.status, r.linhas) for r in res] == [("ok", 2)]
    linhas = list(csv.DictReader((tmp_path / "data/series/selic_meta.csv").open(encoding="utf-8")))
    assert linhas[0] == {"data": "2024-01-02", "valor": "11.75"}
    log = list(csv.DictReader((tmp_path / "data/coleta_log.csv").open(encoding="utf-8")))
    assert log[0]["serie_id"] == "selic_meta" and log[0]["status"] == "ok" and log[0]["ultima_data"] == "2024-01-03"


def test_falha_nao_apaga_csv_anterior(tmp_path: Path):
    alvo = tmp_path / "data/series/selic_meta.csv"
    alvo.parent.mkdir(parents=True)
    alvo.write_text("data,valor\n2020-01-01,1\n", encoding="utf-8")

    def quebra(url):
        raise ErroColeta("fonte fora do ar")

    res = executar.coletar(["selic_meta"], raiz=tmp_path, series=[_serie("selic_meta")], obter=quebra)
    assert res[0].status == "erro"
    assert alvo.read_text(encoding="utf-8") == "data,valor\n2020-01-01,1\n"
    assert "erro" in (tmp_path / "data/coleta_log.csv").read_text(encoding="utf-8")


def test_resposta_vazia_e_erro_e_nao_sobrescreve(tmp_path: Path):
    res = executar.coletar(["selic_meta"], raiz=tmp_path, series=[_serie("selic_meta")], obter=lambda u: [])
    assert res[0].status == "erro" and not (tmp_path / "data/series/selic_meta.csv").exists()


def test_serie_nao_implementada_ou_semimanual_e_ignorada(tmp_path: Path):
    series = [_serie("balanca", "serasa", "saldo"), _serie("rj", "serasa", "x", "semimanual")]
    res = executar.coletar(["balanca", "rj"], raiz=tmp_path, series=series, obter=_sgs_falso)
    assert [r.status for r in res] == ["ignorada", "ignorada"]


def test_sem_ids_coleta_so_o_que_e_automatico_e_implementado(tmp_path: Path):
    series = [_serie("a"), _serie("balanca", "serasa", "saldo"), _serie("rj", "serasa", "x", "semimanual")]
    res = executar.coletar(raiz=tmp_path, series=series, obter=_sgs_falso, inicio=date(2024, 1, 1))
    assert [r.serie_id for r in res] == ["a"]


def test_id_fora_do_catalogo():
    with pytest.raises(ValueError, match="fora do catálogo"):
        executar.coletar(["nao_existe"], series=[_serie("a")])


def test_inicio_respeita_o_inicio_da_serie():
    s = _serie("a", inicio="2012-01")
    assert executar._inicio(s, date(2000, 1, 1)) == date(2012, 1, 1)
    assert executar._inicio(s, date(2020, 5, 1)) == date(2020, 5, 1)


def test_coletar_focus_grava_colunas_do_focus(tmp_path: Path):
    s = _serie("focus_ipca", "olinda", "ExpectativasMercadoAnuais:IPCA")
    res = executar.coletar(
        ["focus_ipca"], raiz=tmp_path, series=[s], obter=lambda u: {"value": [_linha("2026-01-05")]},
        inicio=date(2026, 1, 1),
    )  # fmt: skip
    assert res[0].status == "ok"
    cab = (tmp_path / "data/series/focus_ipca.csv").read_text(encoding="utf-8").splitlines()[0]
    assert cab == ",".join(olinda.COLUNAS)


def test_verificar():
    s = [
        _serie("a"),
        _serie("f", "olinda", "ExpectativasMercadoAnuais:IPCA"),
        _serie("rj", "serasa", "x", "semimanual"),
    ]

    def obter(url):
        return {"value": [_linha("2026-01-05")]} if "olinda" in url else [{"data": "01/12/2026", "valor": "14.75"}]

    saida = executar.verificar(series=s, obter=obter)
    assert [(x[0].id, x[1]) for x in saida] == [("a", "ok"), ("f", "ok")]
    assert saida[0][2] == {"data": "2026-12-01", "valor": "14.75"}


def test_cli_coletar_serie_nao_implementada(capsys):
    assert cli.main(["coletar", "--serie", "cnpjs_negativados"]) == 2
    assert "ignorada" in capsys.readouterr().out


def test_cli_coletar_id_desconhecido(capsys):
    assert cli.main(["coletar", "--serie", "xyz"]) == 2
    assert "fora do catálogo" in capsys.readouterr().err


# ---------- sidra ----------
CABECALHO_SIDRA = {
    "NC": "Nível Territorial (Código)",
    "V": "Valor",
    "D1C": "Brasil (Código)",
    "D2C": "Variável (Código)",
    "D3C": "Trimestre (Código)",
    "D4C": "Setores e subsetores (Código)",
}
CODIGO_PIB = "5932:6561+6562+6564:11255=90707"


def _linha_sidra(valor, variavel, periodo):
    return {"NC": "1", "V": valor, "D1C": "1", "D2C": variavel, "D3C": periodo, "D4C": "90707"}


def test_sidra_interpretar_codigo():
    assert sidra.interpretar_codigo(CODIGO_PIB) == ("5932", ["6561", "6562", "6564"], "11255", "90707")
    with pytest.raises(ErroColeta, match="fora do formato"):
        sidra.interpretar_codigo("5932")


def test_sidra_url():
    url = sidra._url(CODIGO_PIB, "all")
    assert url == (
        "https://servicodados.ibge.gov.br/api/v3/agregados/5932/periodos/all/variaveis/6561|6562|6564"
        "?localidades=N1[all]&classificacao=11255[90707]&view=flat"
    )
    assert "/periodos/-1/" in sidra._url(CODIGO_PIB, "last")


def test_sidra_converte_ordena_e_pula_valores_ausentes():
    dados = [
        CABECALHO_SIDRA,
        _linha_sidra("-0.4", "6564", "202603"),
        _linha_sidra("1.2", "6564", "202602"),
        _linha_sidra("...", "6564", "202604"),
        _linha_sidra("2.1", "6561", "202603"),
    ]
    r = sidra.buscar(CODIGO_PIB, date(2000, 1, 1), obter=lambda u: dados)
    assert r == [
        {"data": "2026-04-01", "variavel": "6564", "valor": "1.2"},
        {"data": "2026-07-01", "variavel": "6561", "valor": "2.1"},
        {"data": "2026-07-01", "variavel": "6564", "valor": "-0.4"},
    ]


def test_sidra_filtra_pelo_inicio_e_ultimo():
    dados = [CABECALHO_SIDRA, _linha_sidra("1", "6564", "199901"), _linha_sidra("-0.4", "6564", "202603")]
    assert [x["data"] for x in sidra.buscar(CODIGO_PIB, date(2000, 1, 1), obter=lambda u: dados)] == ["2026-07-01"]
    assert sidra.ultimo(CODIGO_PIB, obter=lambda u: dados) == {
        "data": "2026-07-01",
        "variavel": "6564",
        "valor": "-0.4",
    }


def test_sidra_formato_inesperado():
    with pytest.raises(ErroColeta, match="sem cabeçalho"):
        sidra.buscar(CODIGO_PIB, date(2000, 1, 1), obter=lambda u: [])
    with pytest.raises(ErroColeta, match="cabeçalho do SIDRA inesperado"):
        sidra.buscar(
            CODIGO_PIB, date(2000, 1, 1), obter=lambda u: [{"V": "Valor"}, _linha_sidra("1", "6564", "202603")]
        )
    with pytest.raises(ErroColeta, match="trimestre inesperado"):
        sidra.buscar(
            CODIGO_PIB, date(2000, 1, 1), obter=lambda u: [CABECALHO_SIDRA, _linha_sidra("1", "6564", "202607")]
        )


def test_coletar_pib_grava_colunas_do_sidra(tmp_path: Path):
    s = _serie("pib_trimestral", "sidra", CODIGO_PIB)
    dados = [CABECALHO_SIDRA, _linha_sidra("-0.4", "6564", "202603")]
    res = executar.coletar(["pib_trimestral"], raiz=tmp_path, series=[s], obter=lambda u: dados)
    assert [(r.status, r.linhas) for r in res] == [("ok", 1)]
    linhas = (tmp_path / "data/series/pib_trimestral.csv").read_text(encoding="utf-8").splitlines()
    assert linhas == ["data,variavel,valor", "2026-07-01,6564,-0.4"]


def test_verificar_inclui_sidra():
    s = _serie("pib_trimestral", "sidra", CODIGO_PIB)
    dados = [CABECALHO_SIDRA, _linha_sidra("-0.4", "6564", "202603")]
    saida = executar.verificar(series=[s], obter=lambda u: dados)
    assert saida[0][1] == "ok" and saida[0][2]["valor"] == "-0.4"


def test_catalogo_rejeita_codigo_sidra_invalido():
    erros = catalogo.validar([_serie("p", "sidra", "5932")])
    assert any("fora do formato" in e for e in erros)


def test_http_post_envia_corpo_e_tenta_de_novo():
    sessao = SessaoFalsa(RespostaFalsa(503), RespostaFalsa(corpo={"ok": True}))
    assert http.enviar_json("u", {"a": 1}, sessao=sessao, espera=0) == {"ok": True}
    assert sessao.corpos == [{"a": 1}, {"a": 1}]


# ---------- comexstat ----------
def _resposta_comex(*meses_e_valores):
    lista = [{"year": str(a), "monthNumber": f"{m:02d}", "metricFOB": str(v)} for a, m, v in meses_e_valores]
    return {"data": {"list": lista}, "success": True, "message": None}


def test_comexstat_janelas_mensais():
    js = comexstat.janelas(date(2000, 1, 15), date(2026, 12, 13))
    assert js[0] == (date(2000, 1, 1), date(2004, 12, 1))
    assert js[1][0] == date(2005, 1, 1) and js[-1][1] == date(2026, 12, 1)
    assert len(js) == 6
    assert comexstat.janelas(date(2026, 9, 1), date(2026, 9, 30)) == [(date(2026, 9, 1), date(2026, 9, 1))]


def test_comexstat_corpo():
    assert comexstat._corpo("export", date(2026, 8, 1), date(2026, 9, 1)) == {
        "flow": "export",
        "monthDetail": True,
        "period": {"from": "2026-08", "to": "2026-09"},
        "filters": [],
        "details": [],
        "metrics": ["metricFOB"],
    }


def test_comexstat_calcula_saldo_por_mes():
    def enviar(url, corpo):
        assert url == comexstat.URL
        if corpo["flow"] == "export":
            return _resposta_comex((2026, 9, 34000), (2026, 8, 30000))
        return _resposta_comex((2026, 8, 25000), (2026, 9, 26000))

    r = comexstat.buscar(date(2026, 8, 1), date(2026, 9, 1), enviar=enviar)
    assert r == [
        {"data": "2026-08-01", "exportacao": "30000", "importacao": "25000", "saldo": "5000"},
        {"data": "2026-09-01", "exportacao": "34000", "importacao": "26000", "saldo": "8000"},
    ]


def test_comexstat_falha_com_mes_so_em_um_fluxo():
    def enviar(url, corpo):
        return _resposta_comex((2026, 9, 1)) if corpo["flow"] == "export" else _resposta_comex()

    with pytest.raises(ErroColeta, match="apenas um dos fluxos"):
        comexstat.buscar(date(2026, 9, 1), date(2026, 9, 1), enviar=enviar)


def test_comexstat_resposta_invalida():
    for ruim in ({"success": False, "message": "erro"}, {"success": True, "data": {}}, []):
        with pytest.raises(ErroColeta):
            comexstat.buscar(date(2026, 9, 1), date(2026, 9, 1), enviar=lambda u, c, r=ruim: r)
    with pytest.raises(ErroColeta, match="fora do formato"):
        comexstat.buscar(
            date(2026, 9, 1),
            date(2026, 9, 1),
            enviar=lambda u, c: {"success": True, "data": {"list": [{"year": "2026"}]}},
        )


def test_comexstat_ultimo_usa_saldo_como_valor():
    def enviar(url, corpo):
        return _resposta_comex((2026, 9, 34000)) if corpo["flow"] == "export" else _resposta_comex((2026, 9, 26000))

    r = comexstat.ultimo(enviar=enviar, hoje=date(2026, 12, 13))
    assert r["data"] == "2026-09-01" and r["valor"] == "8000"


def test_coletar_balanca_grava_colunas(tmp_path: Path):
    s = _serie("balanca_saldo", "comexstat", "saldo")

    def enviar(url, corpo):
        return _resposta_comex((2026, 9, 34000)) if corpo["flow"] == "export" else _resposta_comex((2026, 9, 26000))

    res = executar.coletar(
        ["balanca_saldo"], raiz=tmp_path, series=[s], enviar=enviar, inicio=date(2026, 9, 1), fim=date(2026, 9, 30)
    )
    assert [(r.status, r.linhas) for r in res] == [("ok", 1)]
    linhas = (tmp_path / "data/series/balanca_saldo.csv").read_text(encoding="utf-8").splitlines()
    assert linhas == ["data,exportacao,importacao,saldo", "2026-09-01,34000,26000,8000"]


def test_sgs_pula_janelas_anteriores_ao_inicio_da_serie():
    def obter(url):
        if "dataInicial=01/01/2000" in url:
            raise ErroNaoEncontrado("404")
        return [{"data": "01/03/2011", "valor": "2.5"}]

    r = sgs.buscar("21082", date(2000, 1, 1), date(2015, 1, 1), obter=obter)
    assert r == [{"data": "2011-03-01", "valor": "2.5"}]


def test_sgs_erro_se_todas_as_janelas_derem_404():
    def obter(url):
        raise ErroNaoEncontrado("404")

    with pytest.raises(ErroColeta, match="nenhuma janela"):
        sgs.buscar("999", date(2000, 1, 1), date(2015, 1, 1), obter=obter)
