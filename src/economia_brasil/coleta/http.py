"""Requisição HTTP com tentativas, usada por todos os clientes de coleta."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import requests

STATUS_TEMPORARIOS = (429, 500, 502, 503, 504)
CABECALHOS = {"User-Agent": "economia-brasil/0.1 (+https://github.com/Serg0-Proxy/Dashboard-Economia-Brasileira)"}


class ErroColeta(Exception):
    """Falha ao obter ou interpretar dados de uma fonte."""


class ErroNaoEncontrado(ErroColeta):
    """A fonte respondeu HTTP 404 (no SGS, janela de datas sem nenhum dado)."""


def _com_tentativas(fazer: Callable[[], Any], url: str, tentativas: int, espera: float) -> Any:
    ultimo = "sem tentativas"
    for n in range(1, tentativas + 1):
        try:
            resp = fazer()
            if resp.status_code in STATUS_TEMPORARIOS:
                ultimo = f"HTTP {resp.status_code}"
            elif resp.status_code == 404:
                raise ErroNaoEncontrado(f"{url}: HTTP 404")
            else:
                resp.raise_for_status()
                return resp.json()
        except (requests.ConnectionError, requests.Timeout) as e:
            ultimo = f"{type(e).__name__}"
        except (requests.HTTPError, ValueError) as e:
            raise ErroColeta(f"{url}: {e}") from e
        if n < tentativas:
            time.sleep(espera * n)
    raise ErroColeta(f"{url}: falhou após {tentativas} tentativas ({ultimo})")


def obter_json(url: str, *, tentativas: int = 5, espera: float = 3.0, sessao: Any = None) -> Any:
    """GET que devolve o JSON da resposta.

    Tenta de novo, com espera crescente, em erro de conexão, timeout e HTTP 429/5xx. Outros erros HTTP e
    JSON inválido falham na hora, com `ErroColeta`.
    """
    sessao = sessao or requests.Session()
    return _com_tentativas(lambda: sessao.get(url, timeout=30, headers=CABECALHOS), url, tentativas, espera)


def enviar_json(url: str, corpo: Any, *, tentativas: int = 5, espera: float = 3.0, sessao: Any = None) -> Any:
    """POST com corpo JSON que devolve o JSON da resposta, com as mesmas regras de `obter_json`."""
    sessao = sessao or requests.Session()
    return _com_tentativas(
        lambda: sessao.post(url, json=corpo, timeout=30, headers=CABECALHOS), url, tentativas, espera
    )
