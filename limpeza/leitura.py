"""Leitura dos arquivos como vieram, guardando a linha de origem de cada registro."""

import csv
import io
import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

# Ordem importa: UTF-8 é o da documentação; cp1252 é o que o Excel do Windows
# grava; latin-1 nunca falha, então fica por último como rede de segurança.
CODIFICACOES = ("utf-8-sig", "cp1252", "latin-1")
SEPARADORES = (",", ";", "\t")


@dataclass
class Registro:
    """Uma linha (CSV) ou um objeto (JSON) de entrada.

    linha é onde o registro começa no arquivo (para citar como evidência).
    posicao é o número do registro (1, 2, 3...). É ela que identifica o
    registro, porque num JSON compacto vários objetos ficam na mesma linha.
    """
    arquivo: str
    linha: int
    dados: dict
    posicao: int = 0


@dataclass
class InfoArquivo:
    """O que foi detectado no arquivo, para o relatório."""
    arquivo: str
    codificacao: str
    separador: str | None = None
    tinha_bom: bool = False
    observacoes: list[str] = field(default_factory=list)


def ler_texto(caminho: Path) -> tuple[str, InfoArquivo]:
    """Lê o arquivo tentando as codificações em ordem."""
    conteudo = caminho.read_bytes()
    for codificacao in CODIFICACOES:
        try:
            texto = conteudo.decode(codificacao)
        except UnicodeDecodeError:
            continue
        info = InfoArquivo(caminho.name, codificacao)
        info.tinha_bom = conteudo.startswith(b"\xef\xbb\xbf")
        if codificacao != "utf-8-sig":
            info.observacoes.append(f"não está em UTF-8; lido como {codificacao}")
        return texto, info
    raise AssertionError("latin-1 decodifica qualquer byte")  # nunca chega aqui


def detectar_separador(cabecalho: str) -> str:
    """O separador é o caractere que mais aparece no cabeçalho.

    Olho só o cabeçalho porque os dados podem ter vírgula decimal
    ("45.000,00"), o que confundiria uma contagem no arquivo inteiro.
    """
    contagens = {sep: cabecalho.count(sep) for sep in SEPARADORES}
    separador = max(contagens, key=contagens.get)
    if contagens[separador] == 0:
        raise ValueError(f"não achei separador no cabeçalho: {cabecalho!r}")
    return separador


def ler_csv(caminho: Path, colunas_obrigatorias: set[str]) -> tuple[list[Registro], InfoArquivo]:
    texto, info = ler_texto(caminho)
    primeira_linha = texto.splitlines()[0] if texto else ""
    info.separador = detectar_separador(primeira_linha)

    leitor = csv.reader(io.StringIO(texto, newline=""), delimiter=info.separador)
    cabecalho = [coluna.strip() for coluna in next(leitor)]
    faltando = colunas_obrigatorias - set(cabecalho)
    if faltando:
        raise ValueError(f"{caminho.name}: faltam as colunas {sorted(faltando)}")

    registros = []
    for valores in leitor:
        if not any(v.strip() for v in valores):
            continue  # linha em branco no fim do arquivo
        dados = dict(zip(cabecalho, (v.strip() for v in valores)))
        if len(valores) != len(cabecalho):
            dados["_erro_colunas"] = f"{len(valores)} colunas, esperado {len(cabecalho)}"
        registros.append(Registro(caminho.name, leitor.line_num, dados, len(registros) + 1))
    return registros, info


def ler_json(caminho: Path) -> tuple[list[Registro], InfoArquivo]:
    """Lê uma lista de objetos. Números com casa decimal viram Decimal, nunca float."""
    texto, info = ler_texto(caminho)
    objetos = json.loads(texto, parse_float=Decimal)
    if not isinstance(objetos, list):
        raise ValueError(f"{caminho.name}: esperava uma lista de objetos")
    linhas = linhas_dos_objetos(texto)
    registros = []
    for posicao, objeto in enumerate(objetos):
        linha = linhas[posicao] if posicao < len(linhas) else 0
        dados = objeto if isinstance(objeto, dict) else {"_erro_objeto": repr(objeto)}
        registros.append(Registro(caminho.name, linha, dados, posicao + 1))
    return registros, info


def linhas_dos_objetos(texto: str) -> list[int]:
    """Linha onde começa cada objeto da lista principal do JSON.

    O módulo json não informa linhas, então percorro o texto contando
    chaves, pulando o que está dentro de strings.
    """
    linhas = []
    linha_atual, profundidade = 1, 0
    dentro_de_string = escapado = False
    for caractere in texto:
        if caractere == "\n":
            linha_atual += 1
        if dentro_de_string:
            if escapado:
                escapado = False
            elif caractere == "\\":
                escapado = True
            elif caractere == '"':
                dentro_de_string = False
        elif caractere == '"':
            dentro_de_string = True
        elif caractere in "[{":
            if caractere == "{" and profundidade == 1:
                linhas.append(linha_atual)
            profundidade += 1
        elif caractere in "]}":
            profundidade -= 1
    return linhas
