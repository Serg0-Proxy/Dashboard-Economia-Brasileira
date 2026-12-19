import re
from pathlib import Path

import pytest
import yaml

from economia_brasil import cli

PASTA = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def _ler(nome: str) -> dict:
    return yaml.safe_load((PASTA / nome).read_text(encoding="utf-8"))


def _gatilhos(fluxo: dict) -> dict:
    return fluxo.get("on") or fluxo[True]  # o YAML 1.1 lê a chave `on` como booleano


def _comandos(fluxo: dict) -> list[str]:
    linhas = []
    for job in fluxo["jobs"].values():
        for passo in job.get("steps", []):
            linhas += passo.get("run", "").splitlines()
    return [x.strip() for x in linhas if x.strip()]


def test_ci_roda_testes_e_valida_os_dados():
    comandos = _comandos(_ler("ci.yml"))
    for esperado in ("ruff check .", "pytest", "economia catalogo --validar", "economia validar", "economia conferir"):
        assert esperado in comandos


def test_deploy_publica_no_pages_com_as_permissoes_certas():
    fluxo = _ler("deploy.yml")
    assert {"push", "workflow_dispatch", "workflow_call"} <= set(_gatilhos(fluxo))
    assert fluxo["permissions"]["pages"] == "write" and fluxo["permissions"]["id-token"] == "write"
    assert fluxo["jobs"]["publicar"]["needs"] == "construir"
    assert fluxo["jobs"]["publicar"]["environment"]["name"] == "github-pages"
    comandos = _comandos(fluxo)
    assert comandos.index("economia validar") < comandos.index("economia build")  # valida antes de gerar
    assert fluxo["concurrency"]["cancel-in-progress"] is False


def test_atualizacao_so_grava_e_publica_se_tudo_der_certo():
    fluxo = _ler("atualizar-dados.yml")
    gatilhos = _gatilhos(fluxo)
    cron = gatilhos["schedule"][0]["cron"]
    assert len(cron.split()) == 5 and cron.split()[4] == "1-5"  # dias úteis
    assert "workflow_dispatch" in gatilhos
    atualizar, publicar = fluxo["jobs"]["atualizar"], fluxo["jobs"]["publicar"]
    passos = {p.get("name"): p for p in atualizar["steps"] if "name" in p}
    nomes = list(passos)
    # coletar -> validar -> testar -> verificar mudança -> gravar (nessa ordem, e sem `continue-on-error`)
    ordem = [
        "Coletar as séries por API",
        "Validar os dados coletados",
        "Testar",
        "Verificar se algum dado mudou",
        "Gravar no repositório",
    ]
    assert [nomes.index(n) for n in ordem] == sorted(nomes.index(n) for n in ordem)
    assert not any(p.get("continue-on-error") for p in atualizar["steps"])
    assert "mudou == 'true'" in passos["Gravar no repositório"]["if"]
    assert (
        "git diff --quiet -- data/series" in passos["Verificar se algum dado mudou"]["run"]
    )  # o log sozinho não conta
    assert publicar["needs"] == "atualizar" and publicar["uses"] == "./.github/workflows/deploy.yml"
    assert "mudou == 'true'" in publicar["if"]
    assert atualizar["permissions"]["contents"] == "write"


@pytest.mark.parametrize("nome", ["ci.yml", "deploy.yml", "atualizar-dados.yml"])
def test_comandos_usados_existem_na_cli(nome):
    subcomandos = {m.group(1) for linha in _comandos(_ler(nome)) if (m := re.match(r"economia (\S+)", linha))}
    assert subcomandos
    for sub in subcomandos:
        with pytest.raises(SystemExit) as saida:
            cli.main([sub, "--help"])
        assert saida.value.code == 0, f"`economia {sub}` não existe"
