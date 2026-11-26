from decimal import Decimal

from limpeza.leitura import detectar_separador, ler_csv, ler_json, linhas_dos_objetos


def test_csv_latin1_com_ponto_e_virgula(tmp_path):
    """Formato que o Excel pt-BR grava (como o tribunal.csv do case)."""
    caminho = tmp_path / "tribunal.csv"
    caminho.write_bytes(
        "numero_processo;ente_devedor;valor_face\r\n"
        "0045678-43.2021.5.02.0011;União;9.800,00\r\n".encode("latin-1"))
    registros, info = ler_csv(caminho, {"numero_processo", "ente_devedor", "valor_face"})
    assert info.codificacao == "cp1252"
    assert info.separador == ";"
    assert info.observacoes  # avisa que não estava em UTF-8
    assert registros[0].dados["ente_devedor"] == "União"
    assert registros[0].dados["valor_face"] == "9.800,00"
    assert registros[0].linha == 2


def test_csv_utf8_com_bom_e_virgula(tmp_path):
    caminho = tmp_path / "hub.csv"
    caminho.write_bytes("﻿processo,ente\n0012345-10.2019.8.26.0053,São Paulo\n".encode("utf-8"))
    registros, info = ler_csv(caminho, {"processo", "ente"})
    assert info.codificacao == "utf-8-sig" and info.tinha_bom
    assert info.separador == ","
    assert list(registros[0].dados) == ["processo", "ente"]  # BOM não gruda no nome da coluna


def test_separador_olha_so_o_cabecalho():
    assert detectar_separador("numero_processo;ente_devedor;valor_face") == ";"
    assert detectar_separador("processo,ente,valor_face") == ","


def test_json_numero_decimal_vira_decimal_e_guarda_linha(tmp_path):
    caminho = tmp_path / "pagamentos.json"
    caminho.write_text('[\n  {"valor": 1200.0},\n  {"valor": "a { dentro de string"}\n]', encoding="utf-8")
    registros, _ = ler_json(caminho)
    assert isinstance(registros[0].dados["valor"], Decimal)
    assert [r.linha for r in registros] == [2, 3]


def test_linhas_dos_objetos_ignora_chaves_dentro_de_string():
    texto = '[\n{"a": "}{"},\n\n{"b": {"c": 1}}\n]'
    assert linhas_dos_objetos(texto) == [2, 4]


def test_json_compacto_em_uma_linha_nao_mistura_registros(tmp_path):
    """Bug achado pelos testes: identificar registro só pela linha quebrava aqui."""
    caminho = tmp_path / "pagamentos.json"
    caminho.write_text('[{"evento_id": "a"}, {"evento_id": "b"}]', encoding="utf-8")
    registros, _ = ler_json(caminho)
    assert [(r.linha, r.posicao) for r in registros] == [(1, 1), (1, 2)]
