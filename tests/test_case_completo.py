"""Roda o programa nos dados reais do case e confere os números da análise."""

import hashlib
from decimal import Decimal
from pathlib import Path

import pytest

from limpeza.programa import executar

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "case-candidato" / "dados"

# sha256 dos arquivos como foram recebidos (commit inicial do repositório)
ORIGINAIS = {
    "DOCUMENTACAO_TRIBUNAL.md": "4661234c59b848d27953c8ec0c5f1d1822b72602de01b53effe64a4d85082689",
    "ENUNCIADO.md": "214a52dd4537487a97475c370bb2e6891fce00245c6151ab0f8c2e4469a4e92d",
    "schema.sql": "8fdd4a1ea56ac8ddc13ffb2b5dfe99be1abf6393dc4e80501b8a092ab101cdca",
    "dados/apresentacoes.json": "0da8be22859b58fa618fae00fedad2afead6605da6c6184e7de8e8d26a93ccc2",
    "dados/hub.csv": "75fcf6e07dc05078c35b5c7d4a3b1d38cfb3df165ab05cf5d73e155a73b83108",
    "dados/pagamentos.json": "83e761b199bfea3413e4b614ac2c55643f2ccd0bd294d365af02a839de8f2cf8",
    "dados/tribunal.csv": "0ce8aab43966f28bb12920956b38bb2573454c49c997f20e0dae07a8c7b2c841",
}


@pytest.fixture(scope="module")
def resultado():
    return executar(DADOS)


@pytest.mark.parametrize("nome, sha256", ORIGINAIS.items())
def test_arquivos_originais_nao_foram_alterados(nome, sha256):
    conteudo = (RAIZ / "case-candidato" / nome).read_bytes()
    assert hashlib.sha256(conteudo).hexdigest() == sha256


def test_total_pago_por_processo(resultado):
    totais = {p: t.total_pago for p, t in resultado.pagamentos.totais.items()}
    assert totais == {
        "0012345-10.2019.8.26.0053": Decimal("2500.50"),   # ev-001 (15.500) em dúvida
        "0023456-21.2020.8.26.0053": Decimal("9200"),      # 8.000 + 1.200 (sem máscara)
        "0034567-32.2018.8.26.0405": Decimal("0"),         # pagamento - estorno
        "0045678-43.2021.5.02.0011": Decimal("3000"),
        "0067890-65.2016.8.26.0053": Decimal("4000"),      # ausente no hub, mas está no tribunal
    }


def test_prazos_recalculados(resultado):
    prazos = {p.processo: p.prazo_pagamento.isoformat() for p in resultado.conciliacao.precatorios.values()}
    assert prazos["0012345-10.2019.8.26.0053"] == "2026-12-31"  # hub diz 2027
    assert prazos["0045678-43.2021.5.02.0011"] == "2026-12-31"
    assert prazos["0067890-65.2016.8.26.0053"] == "2025-12-31"


def test_divergencias_encontradas(resultado):
    divergencias = {(d.processo[:7], d.campo) for d in resultado.conciliacao.divergencias}
    assert divergencias == {
        ("0012345", "prazo_pagamento"),
        ("0023456", "valor_face"),
        ("0045678", "ente_devedor"),
        ("0056789", "prazo_pagamento"),
    }


def test_destinos(resultado):
    contagem = {d: len(resultado.ocorrencias.do_destino(d))
                for d in ("aceito", "corrigido", "descartado", "duvida")}
    assert contagem == {"aceito": 11, "corrigido": 10, "descartado": 2, "duvida": 6}
    assert sum(contagem.values()) == 5 + 5 + 6 + 13  # toda linha de entrada


def test_dv_bloqueante_esvazia_a_base_com_numeros_ficticios():
    assert executar(DADOS, dv_bloqueante=True).conciliacao.precatorios == {}
