"""Monta pastas de entrada pequenas para os testes de ponta a ponta."""

import json
from pathlib import Path

import pytest

PROCESSO_A = "0012345-10.2019.8.26.0053"
PROCESSO_B = "0034567-32.2018.8.26.0405"

TRIBUNAL_PADRAO = (
    "numero_processo;ente_devedor;valor_face\r\n"
    f"{PROCESSO_A};Município de São Paulo;45.000,00\r\n"
    f"{PROCESSO_B};Estado de São Paulo;12.500,00\r\n"
)
HUB_PADRAO = (
    "processo,ente,valor_face,apresentado_em,prazo_pagamento\n"
    f"{PROCESSO_A},MUNICIPIO DE SAO PAULO,45000.00,2025-01-10,2026-12-31\n"
    f"{PROCESSO_B},Estado de São Paulo,12500.00,2024-02-29,2025-12-31\n"
)
APRESENTACOES_PADRAO = [
    {"processo": PROCESSO_A, "apresentado_em": "2025-01-10"},
    {"processo": PROCESSO_B, "apresentado_em": "2024-02-29"},
]


def evento(evento_id, valor, processo=PROCESSO_A, data="2025-06-01", tipo="pagamento",
           atualizado_em="2025-06-01T10:00:00-03:00"):
    return {"evento_id": evento_id, "processo": processo, "valor": valor,
            "data_pagamento": data, "tipo": tipo, "atualizado_em": atualizado_em}


@pytest.fixture
def criar_entrada(tmp_path):
    """criar_entrada(pagamentos=[...]) -> pasta pronta para limpeza.programa.executar.

    pagamentos pode ser uma lista de eventos (vira pagamentos.json) ou um
    dicionário {nome_do_arquivo: lista}, para simular vários dias.
    """
    def _criar(pagamentos, tribunal=TRIBUNAL_PADRAO, hub=HUB_PADRAO,
               apresentacoes=APRESENTACOES_PADRAO) -> Path:
        pasta = tmp_path / "entrada"
        pasta.mkdir(exist_ok=True)
        (pasta / "tribunal.csv").write_bytes(tribunal.encode("cp1252"))
        (pasta / "hub.csv").write_bytes(hub.encode("utf-8"))
        (pasta / "apresentacoes.json").write_text(json.dumps(apresentacoes), encoding="utf-8")
        arquivos = pagamentos if isinstance(pagamentos, dict) else {"pagamentos.json": pagamentos}
        for nome, eventos in arquivos.items():
            (pasta / nome).write_text(json.dumps(eventos, ensure_ascii=False, indent=2), encoding="utf-8")
        return pasta
    return _criar
