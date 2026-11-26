"""Regras de pagamento testadas de ponta a ponta (lendo arquivos de verdade)."""

from decimal import Decimal

from limpeza.programa import executar

from conftest import PROCESSO_A, PROCESSO_B, evento


def total_de(resultado, processo):
    return resultado.pagamentos.totais[processo].total_pago


def destino_de(resultado, linha, arquivo="pagamentos.json"):
    return next(o.destino for o in resultado.ocorrencias.itens if (o.arquivo, o.linha) == (arquivo, linha))


# ---------------------------------------------------------------- deduplicação

def test_versao_mais_nova_vence_mesmo_vindo_antes_no_arquivo(criar_entrada):
    nova = evento("ev-1", 15500, atualizado_em="2025-06-02T09:00:00-03:00")
    antiga = evento("ev-1", 15000, atualizado_em="2025-06-01T10:00:00-03:00")
    resultado = executar(criar_entrada([nova, antiga]))
    assert total_de(resultado, PROCESSO_A) == Decimal("15500")
    descartes = resultado.ocorrencias.do_destino("descartado")
    assert len(descartes) == 1 and "substituída" in descartes[0].motivos[0]


def test_versao_mais_nova_compara_instante_e_nao_texto(criar_entrada):
    # 10h em Brasília (13h UTC) é depois de 12h UTC, embora "10" < "12" como texto
    a = evento("ev-1", 100, atualizado_em="2025-06-01T12:00:00Z")
    b = evento("ev-1", 200, atualizado_em="2025-06-01T10:00:00-03:00")
    assert total_de(executar(criar_entrada([a, b])), PROCESSO_A) == Decimal("200")


def test_copia_identica_e_descartada_e_nao_soma(criar_entrada):
    resultado = executar(criar_entrada([evento("ev-1", "2.500,50"), evento("ev-1", "2.500,50")]))
    assert total_de(resultado, PROCESSO_A) == Decimal("2500.50")
    assert destino_de(resultado, linha=2) == "corrigido"     # primeira: valor em texto convertido
    assert destino_de(resultado, linha=10) == "descartado"   # segunda: cópia


def test_versoes_diferentes_com_mesmo_atualizado_em_vao_para_duvida(criar_entrada):
    resultado = executar(criar_entrada([evento("ev-1", 100), evento("ev-1", 200)]))
    assert total_de(resultado, PROCESSO_A) == 0
    assert len(resultado.pagamentos.em_duvida) == 2


# ---------------------------------------------------------------- idempotência

def tabelas_da_base(resultado):
    """O que importa para a base: totais e pagamentos válidos (sem a coluna origem)."""
    totais = {p: (t.total_pago, t.pagamentos, t.estornos) for p, t in resultado.pagamentos.totais.items()}
    validos = [(p.evento_id, p.valor_com_sinal, p.data_pagamento) for p in resultado.pagamentos.validos]
    return totais, validos


EVENTOS = [
    evento("ev-1", 1000, data="2025-06-01", atualizado_em="2025-06-01T10:00:00-03:00"),
    evento("ev-2", 2000, data="2025-06-03", atualizado_em="2025-06-03T10:00:00-03:00"),
    evento("ev-3", 500, processo=PROCESSO_B, data="2025-06-05", atualizado_em="2025-06-05T10:00:00-03:00"),
    evento("ev-1", 1100, data="2025-06-01", atualizado_em="2025-06-06T10:00:00-03:00"),  # correção
]


def test_rodar_duas_vezes_da_o_mesmo_resultado(criar_entrada):
    pasta = criar_entrada(EVENTOS)
    assert tabelas_da_base(executar(pasta)) == tabelas_da_base(executar(pasta))


def test_janelas_de_7_dias_sobrepostas_nao_somam_duas_vezes(criar_entrada):
    """Simula o fluxo real: cada arquivo diário repete os eventos dos dias anteriores."""
    uma_vez = executar(criar_entrada(EVENTOS))
    sobrepostas = executar(criar_entrada({
        "pagamentos_dia1.json": EVENTOS[:2],
        "pagamentos_dia2.json": EVENTOS[:3],
        "pagamentos_dia3.json": EVENTOS,       # traz tudo de novo, mais a correção
        "pagamentos_dia3_reprocessado.json": EVENTOS,  # operador rodou de novo após falha
    }))
    assert tabelas_da_base(sobrepostas) == tabelas_da_base(uma_vez)
    assert total_de(sobrepostas, PROCESSO_A) == Decimal("3100")  # 1100 (corrigido) + 2000
    # no sistema atual, que soma tudo, seriam 1000+2000 + 1000+2000 + 2x(1000+2000+1100) = 14200


# ---------------------------------------------------------------- tipo e valor

def test_estorno_subtrai_do_total(criar_entrada):
    resultado = executar(criar_entrada([
        evento("ev-6", 5000, processo=PROCESSO_B, data="2025-02-20", atualizado_em="2025-02-20T10:00:00-03:00"),
        evento("ev-7", 5000, processo=PROCESSO_B, data="2025-02-21", tipo="estorno",
               atualizado_em="2025-02-21T10:00:00-03:00"),
    ]))
    total = resultado.pagamentos.totais[PROCESSO_B]
    assert total.total_pago == 0
    assert (total.pagamentos, total.estornos) == (1, 1)


def test_tipo_desconhecido_vai_para_duvida(criar_entrada):
    resultado = executar(criar_entrada([evento("ev-1", 100, tipo="ajuste")]))
    assert total_de(resultado, PROCESSO_A) == 0
    assert "tipo desconhecido" in resultado.pagamentos.em_duvida[0].motivos[0]


def test_valor_negativo_vai_para_duvida_e_nao_vira_estorno_sozinho(criar_entrada):
    resultado = executar(criar_entrada([evento("ev-1", 1000), evento("ev-2", -200)]))
    assert total_de(resultado, PROCESSO_A) == Decimal("1000")
    assert resultado.pagamentos.em_duvida[0].evento_id == "ev-2"


def test_valor_nulo_vai_para_duvida(criar_entrada):
    resultado = executar(criar_entrada([evento("ev-1", None)]))
    assert total_de(resultado, PROCESSO_A) == 0
    assert "null" in resultado.pagamentos.em_duvida[0].motivos[0]


def test_valor_texto_br_e_data_br_sao_corrigidos(criar_entrada):
    resultado = executar(criar_entrada([
        evento("ev-2", "2.500,50", data="10/04/2025", atualizado_em="2025-04-10T09:00:00-03:00")]))
    assert total_de(resultado, PROCESSO_A) == Decimal("2500.50")
    assert destino_de(resultado, 2) == "corrigido"


# ---------------------------------------------------------------- processo e datas

def test_processo_sem_mascara_e_corrigido_e_soma_no_mesmo_precatorio(criar_entrada):
    resultado = executar(criar_entrada([
        evento("ev-1", 8000), evento("ev-2", 1200, processo=PROCESSO_A.replace("-", "").replace(".", ""))]))
    assert total_de(resultado, PROCESSO_A) == Decimal("9200")


def test_processo_vazio_ou_desconhecido_vai_para_duvida(criar_entrada):
    resultado = executar(criar_entrada([
        evento("ev-1", 750, processo=""), evento("ev-2", 4000, processo="0067890-65.2016.8.26.0053")]))
    assert {e.evento_id for e in resultado.pagamentos.em_duvida} == {"ev-1", "ev-2"}


def test_pagamento_antes_da_apresentacao_vai_para_duvida(criar_entrada):
    # PROCESSO_A foi apresentado em 2025-01-10
    resultado = executar(criar_entrada([
        evento("ev-1", 100, data="2025-01-09", atualizado_em="2025-01-09T10:00:00-03:00")]))
    assert "antes da apresentação" in resultado.pagamentos.em_duvida[0].motivos[0]


def test_data_de_pagamento_depois_do_atualizado_em_vai_para_duvida(criar_entrada):
    # protege contra ler 04/10 como 10 de abril quando era 4 de outubro, e vice-versa
    resultado = executar(criar_entrada([
        evento("ev-1", 100, data="04/10/2025", atualizado_em="2025-04-10T09:00:00-03:00")]))
    assert "posterior ao atualizado_em" in resultado.pagamentos.em_duvida[0].motivos[0]


def test_toda_linha_de_entrada_tem_destino(criar_entrada):
    eventos = EVENTOS + [evento("ev-9", None), evento("", 10)]
    resultado = executar(criar_entrada(eventos))  # executar já chama ocorrencias.conferir
    linhas_de_pagamento = [o for o in resultado.ocorrencias.itens if o.arquivo == "pagamentos.json"]
    assert len(linhas_de_pagamento) == len(eventos)


def test_processo_como_numero_vai_para_duvida_sem_quebrar(criar_entrada):
    resultado = executar(criar_entrada([evento("ev-1", 100, processo=1234510201982600)]))
    assert resultado.pagamentos.em_duvida[0].evento_id == "ev-1"


def test_duvida_na_deduplicacao_conta_no_precatorio_mesmo_sem_mascara(criar_entrada):
    sem_mascara = PROCESSO_A.replace("-", "").replace(".", "")
    resultado = executar(criar_entrada([evento("ev-1", 100, processo=sem_mascara),
                                        evento("ev-1", 200, processo=sem_mascara)]))
    assert resultado.pagamentos.totais[PROCESSO_A].eventos_em_duvida == 2
