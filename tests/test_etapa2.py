import csv
import sqlite3
from datetime import date, datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

from economia_brasil import armazenamento, banco, catalogo, cli, importar


def _serie(id_, sistema="sgs", coleta="api", unidade="%", frequencia="mensal"):
    base = catalogo.carregar()[0]
    from dataclasses import replace

    return replace(base, id=id_, sistema=sistema, coleta=coleta, unidade=unidade, frequencia=frequencia, codigo="1")


def _csv(raiz: Path, pasta: str, id_: str, colunas, linhas):
    destino = raiz / "data" / pasta / f"{id_}.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(
        "\n".join([",".join(colunas), *[",".join(map(str, linha)) for linha in linhas]]) + "\n", encoding="utf-8"
    )


# ---------- validação ----------
def test_validar_dados_corretos(tmp_path: Path):
    _csv(tmp_path, "series", "a", ("data", "valor"), [("2026-01-01", 1.0), ("2026-02-01", 2.0)])
    rel = armazenamento.validar([_serie("a")], raiz=tmp_path, hoje=date(2026, 3, 1))
    assert rel.erros == [] and rel.avisos == []


def test_validar_pega_arquivo_ausente_colunas_e_vazio(tmp_path: Path):
    _csv(tmp_path, "series", "b", ("data", "x"), [("2026-01-01", 1)])
    _csv(tmp_path, "series", "c", ("data", "valor"), [])
    rel = armazenamento.validar([_serie("a"), _serie("b"), _serie("c")], raiz=tmp_path, hoje=date(2026, 3, 1))
    assert any("a: arquivo ausente" in e and "economia coletar" in e for e in rel.erros)
    assert any("b: colunas" in e for e in rel.erros)
    assert any("c: arquivo sem linhas" in e for e in rel.erros)


def test_validar_pega_arquivo_vazio(tmp_path: Path):
    (tmp_path / "data" / "series").mkdir(parents=True)
    (tmp_path / "data" / "series" / "a.csv").write_text("", encoding="utf-8")
    erros = armazenamento.validar([_serie("a")], raiz=tmp_path, hoje=date(2026, 3, 1)).erros
    assert erros == ["a: arquivo vazio (0 bytes); rode `economia coletar`"]


def test_validar_pega_data_ordem_duplicata_e_valor(tmp_path: Path):
    linhas = [("2026-02-01", 1), ("2026-01-01", 2), ("2026-01-01", 3), ("2026-13-01", 1), ("2026-03-01", "x")]
    _csv(tmp_path, "series", "a", ("data", "valor"), linhas)
    erros = armazenamento.validar([_serie("a")], raiz=tmp_path, hoje=date(2026, 4, 1)).erros
    texto = "\n".join(erros)
    for esperado in ("fora de ordem", "duplicada", "data inválida", "não numérico"):
        assert esperado in texto


def test_validar_limites_de_sanidade(tmp_path: Path):
    _csv(tmp_path, "series", "a", ("data", "valor"), [("2026-01-01", 500)])
    erros = armazenamento.validar([_serie("a", unidade="% do PIB")], raiz=tmp_path, hoje=date(2026, 2, 1)).erros
    assert any("fora do intervalo plausível" in e for e in erros)


def test_validar_avisos_de_defasagem_e_meses_ausentes(tmp_path: Path):
    _csv(tmp_path, "series", "a", ("data", "valor"), [("2025-01-01", 1), ("2025-04-01", 2)])
    rel = armazenamento.validar([_serie("a")], raiz=tmp_path, hoje=date(2026, 12, 1))
    assert rel.erros == []
    assert any("dias atrás" in a for a in rel.avisos) and any("2 período(s) ausente(s)" in a for a in rel.avisos)


def test_validar_sidra_e_olinda_usam_chaves_proprias(tmp_path: Path):
    _csv(tmp_path, "series", "p", ("data", "variavel", "valor"), [("2026-01-01", 6561, 1), ("2026-01-01", 6564, 2)])
    foco = (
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
    _csv(
        tmp_path,
        "series",
        "f",
        foco,
        [("2026-01-05", 2026, 4.5, 4.6, 0.3, 3, 5, 100, 0), ("2026-01-05", 2026, 4.5, 4.6, 0.3, 3, 5, 100, 1)],
    )
    series = [
        _serie("p", "sidra", frequencia="trimestral"),
        _serie("f", "olinda", frequencia="semanal", unidade="% a.a."),
    ]
    assert armazenamento.validar(series, raiz=tmp_path, hoje=date(2026, 1, 20)).erros == []


# ---------- importação da Serasa ----------
def _planilha_inadimplencia(caminho: Path, valores):
    wb = Workbook()
    ws = wb.active
    ws.title = "Empresas Inadimplentes"
    ws.append([None])
    ws.append(["Indicador Serasa Experian de Inadimplência das Empresas"])
    ws.append(["Mês", "Empresas Inadimplentes (milhões)", "Dívidas Negativadas (milhões)"])
    for mes, v in valores:
        ws.append([datetime(mes.year, mes.month, 1), v, 1.0])
    ws.append([datetime(2026, 12, 1), None, None])
    wb.save(caminho)


def _planilha_falencias(caminho: Path, processos, cnpjs):
    wb = Workbook()
    ws = wb.active
    ws.title = "Total de Processos"
    ws.append([None])
    ws.append([None, "Recuperações Judiciais e Extrajudiciais - Processos*"])
    ws.append(["Mês ", "Recuperações Judiciais", None, None, "Recuperações Extrajudiciais"])
    ws.append([None, "Requeridas", "Deferidas", "Concedidas", "Requeridas"])
    for mes, v in processos:
        ws.append([datetime(mes.year, mes.month, 1), v, 1, 1, 0])
    ws.append(["*Os dados estão sujeitos a revisões."])
    ws2 = wb.create_sheet("Total de CNPJs_mensal")
    ws2.append([None])
    ws2.append([None, "Falências e Recuperações - CNPJs "])
    ws2.append(["Mês", "Falências", None, None, "Recuperações Judiciais", None, None, "Recuperações Extrajudiciais"])
    ws2.append(
        [None, "Autofalências", "Requeridas", "Decretadas", "Requeridas", "Deferidas", "Concedidas", "Requeridas"]
    )
    ws2.append([None, "Total", "Total", "Total", "Total", "Total", "Total", "Total"])
    for mes, v in cnpjs:
        ws2.append([datetime(mes.year, mes.month, 1), 9, 9, 9, v, 9, 9, 9])
    wb.save(caminho)


def test_importar_inadimplencia_converte_milhoes_em_cnpjs(tmp_path: Path):
    arq = tmp_path / "inad.xlsx"
    _planilha_inadimplencia(arq, [(date(2026, 9, 1), 9.381868), (date(2026, 10, 1), 9.477)])
    r = importar.importar(arq, raiz=tmp_path)
    assert [(x.serie_id, x.linhas_do_arquivo, x.ultima_data) for x in r] == [("cnpjs_negativados", 2, "2026-10-01")]
    linhas = list(csv.DictReader((tmp_path / "data/manual/cnpjs_negativados.csv").open(encoding="utf-8")))
    assert linhas == [{"data": "2026-09-01", "valor": "9381868"}, {"data": "2026-10-01", "valor": "9477000"}]
    assert "cnpjs_negativados" in (tmp_path / "data/manual/importacoes.csv").read_text(encoding="utf-8")


def test_importar_falencias_gera_processos_e_cnpjs(tmp_path: Path):
    arq = tmp_path / "fal.xlsx"
    _planilha_falencias(
        arq, [(date(2026, 6, 1), 72), (date(2026, 7, 1), 71)], [(date(2026, 6, 1), 182), (date(2026, 7, 1), 203)]
    )
    r = importar.importar(arq, raiz=tmp_path)
    assert {x.serie_id for x in r} == {"rj_processos", "rj_cnpjs"}
    proc = (tmp_path / "data/manual/rj_processos.csv").read_text(encoding="utf-8").splitlines()
    cnpj = (tmp_path / "data/manual/rj_cnpjs.csv").read_text(encoding="utf-8").splitlines()
    assert proc == ["data,valor", "2026-06-01,72", "2026-07-01,71"]
    assert cnpj == ["data,valor", "2026-06-01,182", "2026-07-01,203"]


def test_importar_novo_arquivo_revisa_e_preserva_meses_antigos(tmp_path: Path):
    primeiro, segundo = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    _planilha_falencias(
        primeiro, [(date(2026, 5, 1), 65), (date(2026, 6, 1), 67)], [(date(2026, 5, 1), 1), (date(2026, 6, 1), 2)]
    )
    _planilha_falencias(
        segundo, [(date(2026, 6, 1), 72), (date(2026, 7, 1), 71)], [(date(2026, 6, 1), 3), (date(2026, 7, 1), 4)]
    )
    importar.importar(primeiro, raiz=tmp_path)
    r = importar.importar(segundo, raiz=tmp_path)
    assert {x.total_no_csv for x in r} == {3}
    proc = (tmp_path / "data/manual/rj_processos.csv").read_text(encoding="utf-8").splitlines()
    assert proc == ["data,valor", "2026-05-01,65", "2026-06-01,72", "2026-07-01,71"]


def test_importar_rejeita_planilha_desconhecida_e_cabecalho_trocado(tmp_path: Path):
    wb = Workbook()
    wb.active.title = "Outra"
    wb.save(tmp_path / "x.xlsx")
    with pytest.raises(importar.ErroImportacao, match="não reconhecida"):
        importar.importar(tmp_path / "x.xlsx", raiz=tmp_path)
    ruim = tmp_path / "ruim.xlsx"
    _planilha_inadimplencia(ruim, [(date(2026, 9, 1), 9.0)])
    from openpyxl import load_workbook

    wb = load_workbook(ruim)
    wb["Empresas Inadimplentes"]["B3"] = "Outra coluna"
    wb.save(ruim)
    with pytest.raises(importar.ErroImportacao, match="cabeçalho"):
        importar.importar(ruim, raiz=tmp_path)
    (tmp_path / "lixo.xlsx").write_text("não é xlsx", encoding="utf-8")
    with pytest.raises(importar.ErroImportacao, match="não consegui abrir"):
        importar.importar(tmp_path / "lixo.xlsx", raiz=tmp_path)


# ---------- banco ----------
def test_banco_carrega_todas_as_formas_de_serie(tmp_path: Path):
    _csv(tmp_path, "series", "a", ("data", "valor"), [("2026-01-01", 1.5), ("2026-02-01", 2.5)])
    _csv(
        tmp_path, "series", "p", ("data", "variavel", "valor"), [("2026-07-01", 6561, 1.1), ("2026-07-01", 6564, -0.4)]
    )
    _csv(tmp_path, "series", "b", ("data", "exportacao", "importacao", "saldo"), [("2026-09-01", 34, 26, 8)])
    foco = (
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
    _csv(tmp_path, "series", "f", foco, [("2026-01-05", 2026, 4.5, "", "", "", "", "", 0)])
    _csv(tmp_path, "manual", "m", ("data", "valor"), [("2026-09-01", 9381868)])
    series = [
        _serie("a"), _serie("p", "sidra"), _serie("b", "comexstat"), _serie("f", "olinda"),
        _serie("m", "serasa", "semimanual"), _serie("ausente"),
    ]  # fmt: skip
    con = banco.construir(tmp_path, series=series)
    cobertura = {r[0]: r[1:] for r in con.execute("SELECT * FROM v_cobertura")}
    assert cobertura["a"] == (2, "2026-01-01", "2026-02-01")
    assert cobertura["p"] == (1, "2026-07-01", "2026-07-01")
    assert cobertura["b"] == (1, "2026-09-01", "2026-09-01") and cobertura["f"][0] == 1 and cobertura["m"][0] == 1
    assert "ausente" not in cobertura
    assert con.execute("SELECT valor FROM v_ultimo_valor WHERE serie_id='a'").fetchone() == (2.5,)
    assert con.execute("SELECT media, respondentes FROM focus").fetchone() == (None, None)
    assert con.execute("SELECT COUNT(*) FROM series").fetchone() == (6,)


def test_banco_em_arquivo_e_recriado(tmp_path: Path):
    destino = tmp_path / "x.db"
    banco.construir(tmp_path, destino, series=[_serie("a")]).close()
    banco.construir(tmp_path, destino, series=[_serie("b")]).close()
    ids = [r[0] for r in sqlite3.connect(destino).execute("SELECT id FROM series")]
    assert ids == ["b"]


# ---------- CLI ----------
def test_cli_validar_ok(monkeypatch, capsys):
    monkeypatch.setattr(armazenamento, "validar", lambda: armazenamento.Relatorio(avisos=["x: velho"]))
    assert cli.main(["validar"]) == 0
    assert "Dados ok (1 aviso(s))" in capsys.readouterr().out


def test_cli_validar_retorna_1_com_erros(monkeypatch, capsys):
    rel = armazenamento.Relatorio(erros=["a: algo errado"], avisos=["b: velho"])
    monkeypatch.setattr(armazenamento, "validar", lambda: rel)
    assert cli.main(["validar"]) == 1
    captura = capsys.readouterr()
    assert "AVISO: b: velho" in captura.out and "ERRO: a: algo errado" in captura.err


def test_cli_status_e_banco(tmp_path: Path, monkeypatch, capsys):
    _csv(tmp_path, "series", "a", ("data", "valor"), [("2026-01-01", 1.5), ("2026-02-01", 2.5)])
    original = banco.construir
    monkeypatch.setattr(
        banco, "construir", lambda **kw: original(tmp_path, kw.get("destino", ":memory:"), series=[_serie("a")])
    )
    assert cli.main(["status"]) == 0
    assert "2 linhas  2026-01-01 a 2026-02-01" in capsys.readouterr().out
    destino = tmp_path / "saida.db"
    assert cli.main(["banco", "--saida", str(destino)]) == 0
    assert destino.exists() and "1 séries" in capsys.readouterr().out


def test_cli_importar_serasa(tmp_path: Path, monkeypatch, capsys):
    arq = tmp_path / "inad.xlsx"
    _planilha_inadimplencia(arq, [(date(2026, 9, 1), 9.381868)])
    monkeypatch.setattr(importar.config, "RAIZ", tmp_path)
    original = importar.importar
    monkeypatch.setattr(importar, "importar", lambda a: original(a, raiz=tmp_path))
    assert cli.main(["importar-serasa", str(arq)]) == 0
    assert "cnpjs_negativados" in capsys.readouterr().out
    assert cli.main(["importar-serasa", str(tmp_path / "nao_existe.xlsx")]) == 1


# ---------- a raiz padrão é lida na hora da chamada (defeito que quebrou o CI em 19/12/2026) ----------
def test_raiz_padrao_acompanha_a_configuracao(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(armazenamento.config, "RAIZ", tmp_path)
    series = [_serie("a")]
    assert any("arquivo ausente" in e for e in armazenamento.validar(series).erros)  # não olha o projeto de verdade
    assert armazenamento.caminho(series[0]) == tmp_path / "data" / "series" / "a.csv"
    _csv(tmp_path, "series", "a", ("data", "valor"), [("2026-01-01", 1.5)])
    con = banco.construir(series=series)  # sem passar a raiz
    assert con.execute("SELECT COUNT(*) FROM valores").fetchone() == (1,)


def test_coletar_grava_na_raiz_configurada(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(armazenamento.config, "RAIZ", tmp_path)
    from economia_brasil.coleta import executar

    res = executar.coletar(["a"], series=[_serie("a")], obter=lambda url: [{"data": "02/01/2024", "valor": "1.5"}])
    assert res[0].status == "ok" and (tmp_path / "data" / "series" / "a.csv").exists()
