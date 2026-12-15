from dataclasses import replace

from economia_brasil import catalogo, cli


def test_catalogo_do_projeto_e_valido():
    series = catalogo.carregar()
    assert len(series) == 19
    assert catalogo.validar(series) == []


def test_ids_unicos():
    ids = [s.id for s in catalogo.carregar()]
    assert len(ids) == len(set(ids))


def test_detecta_grupo_e_id_invalidos():
    base = catalogo.carregar()[0]
    erros = catalogo.validar([replace(base, grupo="outro"), replace(base, id="Maiúscula")])
    assert any("grupo inválido" in e for e in erros)
    assert any("id deve usar" in e for e in erros)


def test_detecta_id_duplicado():
    base = catalogo.carregar()[0]
    assert any("duplicado" in e for e in catalogo.validar([base, base]))


def test_semimanual_e_confirmada_exigem_url():
    base = catalogo.carregar()[0]
    erros = catalogo.validar([replace(base, coleta="semimanual", status="confirmado", url_fonte="")])
    assert any("semimanual exige url_fonte" in e for e in erros)
    assert any("confirmada exige url_fonte" in e for e in erros)


def test_codigo_sgs_numerico():
    base = catalogo.carregar()[0]
    assert any("código SGS" in e for e in catalogo.validar([replace(base, codigo="abc")]))


def test_cli_catalogo(capsys):
    assert cli.main(["catalogo"]) == 0
    saida = capsys.readouterr().out
    assert "inadimplencia_pf" in saida
    assert "19 séries, 18 com código confirmado" in saida


def test_cli_validar(capsys):
    assert cli.main(["catalogo", "--validar"]) == 0
    assert "Catálogo ok: 19 séries." in capsys.readouterr().out
