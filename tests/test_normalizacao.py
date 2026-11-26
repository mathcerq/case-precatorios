from datetime import date
from decimal import Decimal

import pytest

from limpeza.normalizacao import (
    ErroDeFormato, calcular_dv_cnj, dv_cnj_valido, formatar_cnj, ler_data, ler_valor,
    normalizar_cnj, normalizar_ente,
)


# ---------------------------------------------------------------- CNJ

def test_cnj_com_e_sem_mascara_dao_a_mesma_chave():
    com, veio_sem_mascara_1 = normalizar_cnj("0023456-21.2020.8.26.0053")
    sem, veio_sem_mascara_2 = normalizar_cnj("00234562120208260053")
    assert com == sem == "00234562120208260053"
    assert (veio_sem_mascara_1, veio_sem_mascara_2) == (False, True)
    assert formatar_cnj(sem) == "0023456-21.2020.8.26.0053"


def test_dv_valido_em_numero_real():
    # processo real do CNJ, usado para conferir o algoritmo
    digitos, _ = normalizar_cnj("0003741-14.2019.2.00.0000")
    assert dv_cnj_valido(digitos)
    assert calcular_dv_cnj(digitos) == "14"


def test_dv_invalido_nos_numeros_do_case():
    digitos, _ = normalizar_cnj("0012345-10.2019.8.26.0053")
    assert not dv_cnj_valido(digitos)
    assert calcular_dv_cnj(digitos) == "72"


def test_trocar_um_digito_invalida_o_dv():
    digitos, _ = normalizar_cnj("0003741-14.2019.2.00.0000")
    trocado = digitos[:3] + "8" + digitos[4:]
    assert not dv_cnj_valido(trocado)


def test_cnj_que_veio_como_numero_perdeu_os_zeros_e_e_erro():
    with pytest.raises(ErroDeFormato):
        normalizar_cnj(234562120208260053)  # 00234562120208260053 sem os zeros


@pytest.mark.parametrize("texto", ["", None, "123", "0012345-10.2019.8.26.005",
                                   "0012345/10.2019.8.26.0053", "0012345-10.2019.8.26.0053x"])
def test_cnj_fora_do_padrao_e_erro(texto):
    with pytest.raises(ErroDeFormato):
        normalizar_cnj(texto)


# ---------------------------------------------------------------- ente

def test_ente_normalizado_ignora_acento_caixa_e_espacos():
    assert normalizar_ente("Município de  São Paulo ") == normalizar_ente("MUNICIPIO DE SAO PAULO")
    assert normalizar_ente("União") != normalizar_ente("Município de Santos")


# ---------------------------------------------------------------- valor

@pytest.mark.parametrize("bruto, esperado", [
    ("2.500,50", Decimal("2500.50")),   # texto BR (ev-002)
    ("2500,50", Decimal("2500.50")),
    ("2500.50", Decimal("2500.50")),
    ("2,500.50", Decimal("2500.50")),
    ("R$ 1.234.567,89", Decimal("1234567.89")),
    (Decimal("1200.0"), Decimal("1200")),  # 1200.0 do JSON (lido com parse_float=Decimal)
    (1200.0, Decimal("1200")),             # mesmo se vier float
    (8000, Decimal("8000")),
    (-200, Decimal("-200")),               # negativo é lido; quem decide é a validação
])
def test_ler_valor(bruto, esperado):
    assert ler_valor(bruto) == esperado


def test_valor_nulo_continua_nulo():
    assert ler_valor(None) is None


def test_float_nao_leva_imprecisao_para_o_decimal():
    assert ler_valor(0.1) == Decimal("0.1")  # Decimal(0.1) daria 0.1000000000000000055...


@pytest.mark.parametrize("bruto", ["2.500", "abc", "", "NaN", "Infinity", True, [1]])
def test_valor_ambiguo_ou_ilegivel_e_erro(bruto):
    with pytest.raises(ErroDeFormato):
        ler_valor(bruto)


# ---------------------------------------------------------------- data

def test_data_iso_e_brasileira():
    assert ler_data("2025-04-10") == (date(2025, 4, 10), None)
    dia, observacao = ler_data("10/04/2025")
    assert dia == date(2025, 4, 10)  # dia/mês, não mês/dia
    assert "DD/MM/AAAA" in observacao


@pytest.mark.parametrize("texto", ["31/02/2025", "2025-13-01", "ontem", "", None])
def test_data_invalida_e_erro(texto):
    with pytest.raises(ErroDeFormato):
        ler_data(texto)
