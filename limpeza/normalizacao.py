"""Funções puras de normalização: número CNJ, nome do ente, valor e data.

Nenhuma função aqui lê arquivo ou guarda estado, por isso são fáceis de testar.
"""

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

FUSO_BRASILIA = ZoneInfo("America/Sao_Paulo")

_CNJ_COM_MASCARA = re.compile(r"^\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}$")
_CNJ_SEM_MASCARA = re.compile(r"^\d{20}$")
_MILHAR_COM_PONTO = re.compile(r"^-?\d{1,3}(\.\d{3})+$")


class ErroDeFormato(ValueError):
    """Valor que não dá para interpretar com segurança."""


# ---------------------------------------------------------------- número CNJ

def normalizar_cnj(texto) -> tuple[str, bool]:
    """Devolve (20 dígitos, veio_sem_mascara).

    Aceita só os dois formatos que aparecem nos arquivos: com máscara
    NNNNNNN-DD.AAAA.J.TR.OOOO ou 20 dígitos seguidos. Qualquer outra coisa
    é erro, para não "consertar" um número digitado errado.
    """
    # Se vier como número no JSON, os zeros à esquerda já se perderam: o texto
    # fica com menos de 20 dígitos e cai no erro abaixo, como deve.
    texto = "" if texto is None else str(texto).strip()
    if _CNJ_COM_MASCARA.match(texto):
        return re.sub(r"\D", "", texto), False
    if _CNJ_SEM_MASCARA.match(texto):
        return texto, True
    if not texto:
        raise ErroDeFormato("número do processo vazio")
    raise ErroDeFormato(f"número do processo fora do padrão CNJ: {texto!r}")


def formatar_cnj(digitos: str) -> str:
    """20 dígitos -> NNNNNNN-DD.AAAA.J.TR.OOOO"""
    d = digitos
    return f"{d[0:7]}-{d[7:9]}.{d[9:13]}.{d[13]}.{d[14:16]}.{d[16:20]}"


def dv_cnj_valido(digitos: str) -> bool:
    """Valida o dígito verificador (módulo 97, Resolução CNJ 65/2008).

    O número NNNNNNN AAAA J TR OOOO DD (DV no final) tem que deixar resto 1
    na divisão por 97.
    """
    sequencial, dv, resto = digitos[0:7], digitos[7:9], digitos[9:20]
    return int(sequencial + resto + dv) % 97 == 1


def calcular_dv_cnj(digitos: str) -> str:
    """DV que o número deveria ter (usado só para mostrar no relatório)."""
    sequencial, resto = digitos[0:7], digitos[9:20]
    return f"{98 - int(sequencial + resto) * 100 % 97:02d}"


# ---------------------------------------------------------------- ente devedor

def normalizar_ente(nome: str | None) -> str:
    """Chave de comparação: sem acento, maiúsculas, espaços simples.

    "Município de  São Paulo" e "MUNICIPIO DE SAO PAULO" viram a mesma chave.
    O nome original continua sendo o que vai para a saída.
    """
    sem_acento = unicodedata.normalize("NFKD", nome or "")
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join(sem_acento.upper().split())


# ---------------------------------------------------------------- valor

def ler_valor(bruto) -> Decimal | None:
    """Converte o valor para Decimal. None continua None.

    Aceita número JSON (int ou Decimal, porque o JSON é lido com
    parse_float=Decimal) e texto nos formatos BR ("2.500,50") e
    com ponto decimal ("2500.50"). Texto ambíguo como "2.500" (dois mil e
    quinhentos ou dois e meio?) é erro.
    """
    if bruto is None:
        return None
    if isinstance(bruto, bool):
        raise ErroDeFormato(f"valor booleano: {bruto!r}")
    if isinstance(bruto, float):
        # Não deveria acontecer (o JSON é lido com parse_float=Decimal),
        # mas se acontecer, str() evita levar a imprecisão do float.
        bruto = str(bruto)
    if isinstance(bruto, (int, Decimal)):
        valor = Decimal(bruto)
    elif isinstance(bruto, str):
        valor = _ler_valor_texto(bruto)
    else:
        raise ErroDeFormato(f"tipo de valor inesperado: {bruto!r}")
    if not valor.is_finite():
        raise ErroDeFormato(f"valor não é um número finito: {bruto!r}")
    return valor


def _ler_valor_texto(texto: str) -> Decimal:
    t = texto.strip().replace("R$", "").replace(" ", "")
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):  # 2.500,50 (BR)
            t = t.replace(".", "").replace(",", ".")
        else:  # 2,500.50 (americano)
            t = t.replace(",", "")
    elif "," in t:  # 2500,50
        t = t.replace(",", ".")
    elif _MILHAR_COM_PONTO.match(t):
        raise ErroDeFormato(f"valor ambíguo (ponto pode ser milhar ou decimal): {texto!r}")
    try:
        return Decimal(t)
    except InvalidOperation:
        raise ErroDeFormato(f"valor ilegível: {texto!r}") from None


# ---------------------------------------------------------------- data

def ler_data(bruto: str | None) -> tuple[date, str | None]:
    """Devolve (dia, observação). A observação diz o que foi convertido.

    Formatos aceitos:
    - AAAA-MM-DD (o da documentação): observação None
    - DD/MM/AAAA: convertido, com observação
    - data e hora ISO com fuso (Z ou -03:00): convertida para o horário de
      Brasília antes de pegar o dia
    - data e hora sem fuso: assume Brasília e avisa
    """
    texto = (bruto or "").strip()
    if not texto:
        raise ErroDeFormato("data vazia")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto):
        return _data_iso(texto), None
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", texto):
        try:
            return datetime.strptime(texto, "%d/%m/%Y").date(), "data em DD/MM/AAAA convertida"
        except ValueError:
            raise ErroDeFormato(f"data inexistente: {texto!r}") from None
    momento = ler_data_hora(texto)
    if momento.tzinfo is None:
        return momento.date(), "data e hora sem fuso, assumido horário de Brasília"
    dia_local = momento.astimezone(FUSO_BRASILIA).date()
    observacao = "data e hora convertida para o horário de Brasília"
    if dia_local != momento.date():
        observacao += f" (em {texto} o dia muda para {dia_local.isoformat()})"
    return dia_local, observacao


def ler_data_hora(texto: str | None) -> datetime:
    """Lê data e hora ISO. Aceita o sufixo Z, que o Python 3.10 não aceita."""
    texto = (texto or "").strip()
    if texto.endswith("Z"):
        texto = texto[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        raise ErroDeFormato(f"data ilegível: {texto!r}") from None


def _data_iso(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ErroDeFormato(f"data inexistente: {texto!r}") from None
