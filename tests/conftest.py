import pytest

from economia_brasil.coleta import executar


@pytest.fixture(autouse=True)
def sem_pausa(monkeypatch):
    monkeypatch.setattr(executar, "PAUSA_ENTRE_SERIES", 0)
