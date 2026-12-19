import os
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

from economia_brasil import build
from sintetico import gerar

JS = Path(__file__).resolve().parent / "js"
PRECISA_DE_NODE = shutil.which("node") is None or not (JS / "node_modules" / "jsdom").exists()


@pytest.mark.skipif(PRECISA_DE_NODE, reason="precisa de Node.js e de `npm install` em tests/js")
def test_logica_da_pagina_em_jsdom(tmp_path: Path):
    gerar(tmp_path)
    html = build.escrever(
        tmp_path / "site" / "index.html", raiz=tmp_path, hoje=date(2026, 12, 16), incluir_plotly=False
    )
    resultado = subprocess.run(
        ["node", str(JS / "pagina.test.js")],
        env={**os.environ, "PAGINA_HTML": str(html)},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "TODOS OS TESTES PASSARAM" in resultado.stdout
