"""Eventos de pagamento: deduplicação, validação e total pago por processo.

Ordem: primeiro deduplica por evento_id (vence o atualizado_em mais novo),
depois valida só a versão vencedora. Se ela for inválida, o evento vai para
dúvida; não volto para a versão antiga, porque o tribunal a substituiu.

O resultado depende só do conjunto de eventos lidos, não de quantas vezes o
programa roda nem de quantos arquivos repetem o mesmo evento: é isso que
torna a importação idempotente.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from .leitura import Registro
from .normalizacao import (
    FUSO_BRASILIA, ErroDeFormato, formatar_cnj, ler_data, ler_data_hora, ler_valor,
    normalizar_cnj,
)
from .ocorrencias import DESCARTADO, DUVIDA, Ocorrencias, decidir_destino
from .precatorios import CONCILIADO, Conciliacao

TIPOS_VALIDOS = {"pagamento": 1, "estorno": -1}  # tipo -> sinal no total


@dataclass
class Pagamento:
    evento_id: str
    processo: str
    tipo: str
    valor: Decimal            # sempre positivo, como no arquivo
    valor_com_sinal: Decimal  # negativo para estorno
    data_pagamento: date
    atualizado_em: str
    origem: str
    destino: str


@dataclass
class EventoEmDuvida:
    evento_id: str
    processo: str             # canônico se deu para ler, senão como veio
    valor: Decimal | None
    origem: str
    motivos: list[str]


@dataclass
class TotalProcesso:
    processo: str
    valor_face: Decimal
    total_pago: Decimal = Decimal("0")
    pagamentos: int = 0
    estornos: int = 0
    eventos_em_duvida: int = 0
    valor_em_duvida: Decimal = Decimal("0")
    alertas: list[str] = field(default_factory=list)

    @property
    def percentual_pago(self) -> Decimal:
        return (self.total_pago / self.valor_face * 100).quantize(Decimal("0.01"))


@dataclass
class ResultadoPagamentos:
    validos: list[Pagamento]
    em_duvida: list[EventoEmDuvida]
    totais: dict[str, TotalProcesso]   # chave: processo canônico


def processar_pagamentos(registros: list[Registro], conciliacao: Conciliacao,
                         ocorrencias: Ocorrencias) -> ResultadoPagamentos:
    resultado = ResultadoPagamentos([], [], {})
    for registro in deduplicar(registros, ocorrencias, resultado):
        _validar(registro, conciliacao, ocorrencias, resultado)
    resultado.validos.sort(key=lambda p: (p.processo, p.data_pagamento, p.evento_id))
    resultado.em_duvida.sort(key=lambda e: (e.processo, e.evento_id))
    resultado.totais = totalizar(resultado, conciliacao)
    return resultado


# ---------------------------------------------------------------- deduplicação

def deduplicar(registros: list[Registro], ocorrencias: Ocorrencias,
               resultado: ResultadoPagamentos) -> list[Registro]:
    """Devolve uma versão por evento_id. As outras são registradas como descartadas."""
    grupos = defaultdict(list)
    for registro in registros:
        evento_id = str(registro.dados.get("evento_id") or "").strip()
        if not evento_id:
            _mandar_para_duvida(registro, ["evento sem evento_id: não dá para deduplicar"],
                                ocorrencias, resultado)
            continue
        grupos[evento_id].append(registro)

    vencedores = []
    for evento_id, grupo in grupos.items():
        versoes = _descartar_copias_identicas(grupo, evento_id, ocorrencias)
        if len(versoes) == 1:
            vencedores.append(versoes[0])
        else:
            vencedor = _escolher_versao_mais_nova(versoes, evento_id, ocorrencias, resultado)
            if vencedor:
                vencedores.append(vencedor)
    return vencedores


def _descartar_copias_identicas(grupo, evento_id, ocorrencias) -> list[Registro]:
    versoes = []
    for registro in grupo:
        original = next((v for v in versoes if v.dados == registro.dados), None)
        if original:
            ocorrencias.registrar(registro, evento_id, DESCARTADO,
                                  [f"cópia idêntica de {_origem(original)}"])
        else:
            versoes.append(registro)
    return versoes


def _escolher_versao_mais_nova(versoes, evento_id, ocorrencias, resultado) -> Registro | None:
    try:
        ordenadas = sorted(versoes, key=lambda r: _momento(r.dados.get("atualizado_em")), reverse=True)
    except ErroDeFormato:
        motivo = "versões diferentes do mesmo evento e atualizado_em ilegível: não dá para saber a mais nova"
        for registro in versoes:
            _mandar_para_duvida(registro, [motivo], ocorrencias, resultado)
        return None

    mais_nova, segunda = ordenadas[0], ordenadas[1]
    if _momento(mais_nova.dados["atualizado_em"]) == _momento(segunda.dados["atualizado_em"]):
        motivo = "versões diferentes do mesmo evento com o mesmo atualizado_em"
        for registro in versoes:
            _mandar_para_duvida(registro, [motivo], ocorrencias, resultado)
        return None

    for antiga in ordenadas[1:]:
        mudancas = _diferencas(antiga.dados, mais_nova.dados)
        ocorrencias.registrar(antiga, evento_id, DESCARTADO, [
            f"substituída pela versão de {_origem(mais_nova)} "
            f"(atualizado_em {mais_nova.dados['atualizado_em']}; mudou {mudancas})"])
    return mais_nova


def _momento(texto) -> datetime:
    """atualizado_em como data e hora com fuso, para comparar versões."""
    momento = ler_data_hora(texto)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=FUSO_BRASILIA)
    return momento


def _diferencas(antiga: dict, nova: dict) -> str:
    campos = [c for c in nova if c != "atualizado_em" and antiga.get(c) != nova.get(c)]
    return ", ".join(f"{c}: {antiga.get(c)} -> {nova.get(c)}" for c in campos) or "só atualizado_em"


# ---------------------------------------------------------------- validação

def _validar(registro: Registro, conciliacao: Conciliacao, ocorrencias: Ocorrencias,
             resultado: ResultadoPagamentos):
    dados = registro.dados
    duvidas, correcoes, alertas = [], [], []

    digitos, precatorio = _validar_processo(dados.get("processo"), conciliacao, duvidas, correcoes)
    tipo = _validar_tipo(dados.get("tipo"), duvidas, correcoes, alertas)
    valor = _validar_valor(dados.get("valor"), tipo, duvidas, correcoes)
    dia = _validar_data(dados.get("data_pagamento"), dados.get("atualizado_em"), duvidas, correcoes)

    if precatorio and dia and precatorio.apresentado_em and dia < precatorio.apresentado_em:
        duvidas.append(f"pago em {dia.isoformat()}, antes da apresentação do precatório "
                       f"em {precatorio.apresentado_em.isoformat()}")

    if precatorio and precatorio.situacao != CONCILIADO:
        alertas.append(f"precatório {precatorio.situacao} (ver conciliação)")

    processo = formatar_cnj(digitos) if digitos else str(dados.get("processo"))
    if duvidas:
        _mandar_para_duvida(registro, duvidas + correcoes + alertas, ocorrencias, resultado,
                            processo=processo, valor=valor)
        return

    evento_id = str(dados["evento_id"]).strip()
    destino = decidir_destino([], correcoes)
    ocorrencias.registrar(registro, evento_id, destino, correcoes + alertas)
    resultado.validos.append(Pagamento(
        evento_id=evento_id,
        processo=processo,
        tipo=tipo,
        valor=valor,
        valor_com_sinal=valor * TIPOS_VALIDOS[tipo],
        data_pagamento=dia,
        atualizado_em=str(dados.get("atualizado_em")),
        origem=_origem(registro),
        destino=destino,
    ))


def _validar_processo(bruto, conciliacao, duvidas, correcoes):
    try:
        digitos, sem_mascara = normalizar_cnj(bruto)
    except ErroDeFormato as erro:
        duvidas.append(f"{erro}: não dá para saber de qual precatório é o pagamento")
        return None, None
    if sem_mascara:
        correcoes.append(f"processo sem máscara ({bruto}) formatado como {formatar_cnj(digitos)}")
    precatorio = conciliacao.precatorios.get(digitos)
    if precatorio is None:
        if digitos in conciliacao.em_duvida:
            duvidas.append(f"precatório em dúvida ({conciliacao.em_duvida[digitos]})")
        else:
            duvidas.append("processo não existe no tribunal.csv nem no hub.csv")
    return digitos, precatorio


def _validar_tipo(bruto, duvidas, correcoes, alertas) -> str | None:
    tipo = str(bruto or "").strip().lower()
    if tipo not in TIPOS_VALIDOS:
        duvidas.append(f"tipo desconhecido: {bruto!r}")
        return None
    if tipo != bruto:
        correcoes.append(f"tipo {bruto!r} normalizado para {tipo!r}")
    if tipo == "estorno":
        alertas.append("estorno: subtrai do total pago (a documentação diz que o tipo é sempre 'pagamento')")
    return tipo


def _validar_valor(bruto, tipo, duvidas, correcoes) -> Decimal | None:
    try:
        valor = ler_valor(bruto)
    except ErroDeFormato as erro:
        duvidas.append(f"valor: {erro}")
        return None
    if valor is None:
        duvidas.append("valor ausente (null)")
    elif valor <= 0:
        duvidas.append(f"valor {valor} não positivo para o tipo {tipo!r}: "
                       "pode ser estorno com tipo errado ou erro de sinal")
    elif isinstance(bruto, str):
        correcoes.append(f"valor em texto ({bruto!r}) convertido para {valor}")
    return valor


def _validar_data(bruto, atualizado_em, duvidas, correcoes) -> date | None:
    try:
        dia, observacao = ler_data(bruto)
    except ErroDeFormato as erro:
        duvidas.append(f"data_pagamento: {erro}")
        return None
    if observacao:
        correcoes.append(f"data_pagamento {bruto!r}: {observacao} ({dia.isoformat()})")
    try:
        dia_da_alteracao = _momento(atualizado_em).astimezone(FUSO_BRASILIA).date()
    except ErroDeFormato:
        return dia  # sem atualizado_em não dá para conferir; a data em si é válida
    if dia > dia_da_alteracao:
        # Protege contra trocar dia e mês: um evento não pode ser alterado antes de acontecer.
        duvidas.append(f"data_pagamento {dia.isoformat()} posterior ao atualizado_em {atualizado_em}")
    return dia


def _mandar_para_duvida(registro, motivos, ocorrencias, resultado, processo=None, valor=None):
    evento_id = str(registro.dados.get("evento_id") or "(sem id)")
    ocorrencias.registrar(registro, evento_id, DUVIDA, motivos)
    if processo is None:
        bruto = registro.dados.get("processo")
        try:
            processo = formatar_cnj(normalizar_cnj(bruto)[0])
        except ErroDeFormato:
            processo = str(bruto)
    if valor is None:
        try:
            valor = ler_valor(registro.dados.get("valor"))
        except ErroDeFormato:
            valor = None
    resultado.em_duvida.append(EventoEmDuvida(evento_id, processo, valor, _origem(registro), motivos))


def _origem(registro: Registro) -> str:
    return f"{registro.arquivo}:{registro.linha}"


# ---------------------------------------------------------------- total

def totalizar(resultado: ResultadoPagamentos, conciliacao: Conciliacao) -> dict[str, TotalProcesso]:
    """Total pago = pagamentos aceitos - estornos aceitos. Dúvida não entra."""
    totais = {
        p.processo: TotalProcesso(p.processo, p.valor_face)
        for p in sorted(conciliacao.precatorios.values(), key=lambda p: p.processo)
    }
    for pagamento in resultado.validos:
        total = totais[pagamento.processo]
        total.total_pago += pagamento.valor_com_sinal
        if pagamento.tipo == "estorno":
            total.estornos += 1
        else:
            total.pagamentos += 1
    for evento in resultado.em_duvida:
        if evento.processo in totais:
            total = totais[evento.processo]
            total.eventos_em_duvida += 1
            total.valor_em_duvida += evento.valor or 0
    for total in totais.values():
        if total.total_pago > total.valor_face:
            total.alertas.append("total pago maior que o valor de face")
        if total.total_pago < 0:
            total.alertas.append("total pago negativo (mais estorno que pagamento)")
    return totais
