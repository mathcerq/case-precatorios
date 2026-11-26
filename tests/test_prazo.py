from datetime import date

import pytest

from limpeza.normalizacao import ler_data
from limpeza.prazo import calcular_prazo


@pytest.mark.parametrize("apresentado, prazo", [
    (date(2025, 4, 2), date(2026, 12, 31)),    # exatamente no corte: ainda "até 2 de abril"
    (date(2025, 4, 3), date(2027, 12, 31)),    # um dia depois
    (date(2025, 1, 1), date(2026, 12, 31)),
    (date(2025, 12, 31), date(2027, 12, 31)),
    (date(2024, 2, 29), date(2025, 12, 31)),   # ano bissexto não quebra a conta
    (date(2023, 12, 31), date(2025, 12, 31)),  # 0067890, já vencido
])
def test_regra_do_dois_de_abril(apresentado, prazo):
    assert calcular_prazo(apresentado) == prazo


@pytest.mark.parametrize("texto, dia_em_brasilia, prazo", [
    # 0045678: 23h30 em Brasília ainda é 02/04 (em UTC já seria 03/04)
    ("2025-04-02T23:30:00-03:00", date(2025, 4, 2), date(2026, 12, 31)),
    # 0056789: 01h UTC de 03/04 é 22h de 02/04 em Brasília; o hub errou este
    ("2025-04-03T01:00:00Z", date(2025, 4, 2), date(2026, 12, 31)),
    # borda da meia-noite em Brasília (03:00 UTC)
    ("2025-04-03T02:59:59Z", date(2025, 4, 2), date(2026, 12, 31)),
    ("2025-04-03T03:00:00Z", date(2025, 4, 3), date(2027, 12, 31)),
    # outro fuso: 00h30 em Lisboa (+01:00) de 03/04 ainda é 02/04 em Brasília
    ("2025-04-03T00:30:00+01:00", date(2025, 4, 2), date(2026, 12, 31)),
])
def test_data_com_fuso_vira_dia_de_brasilia_antes_do_prazo(texto, dia_em_brasilia, prazo):
    dia, observacao = ler_data(texto)
    assert dia == dia_em_brasilia
    assert calcular_prazo(dia) == prazo
    assert observacao  # a conversão sempre é registrada


def test_data_hora_sem_fuso_assume_brasilia_e_avisa():
    dia, observacao = ler_data("2025-04-02T23:30:00")
    assert dia == date(2025, 4, 2)
    assert "sem fuso" in observacao


def test_29_de_fevereiro_em_ano_nao_bissexto_e_erro():
    with pytest.raises(ValueError):
        ler_data("2025-02-29")
