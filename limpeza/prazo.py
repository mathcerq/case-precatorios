"""Prazo constitucional de pagamento do precatório."""

from datetime import date

# Apresentado até este dia (inclusive): paga até 31/12 do ano seguinte.
# Depois dele: até 31/12 do ano subsequente ao seguinte.
DIA_DE_CORTE = (4, 2)  # (mês, dia) = 2 de abril


def calcular_prazo(apresentado_em: date) -> date:
    """Recebe o DIA da apresentação já no horário de Brasília.

    A conversão de fuso fica em normalizacao.ler_data, para esta função
    trabalhar só com datas.
    """
    ate_o_corte = (apresentado_em.month, apresentado_em.day) <= DIA_DE_CORTE
    anos_a_somar = 1 if ate_o_corte else 2
    return date(apresentado_em.year + anos_a_somar, 12, 31)
