"""Conciliação dos precatórios: tribunal.csv x hub.csv x apresentacoes.json.

Regras (aprovadas na Etapa 3):
- chave de comparação: os 20 dígitos do número CNJ
- tribunal.csv é a fonte da verdade para ente e valor de face
- apresentacoes.json é a fonte da data de apresentação
- hub.csv serve para comparar; o que diverge é listado e vale o tribunal
- processo só no hub: dúvida (fora da base)
- processo só no tribunal: entra, com alerta
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .leitura import Registro
from .normalizacao import (
    ErroDeFormato, calcular_dv_cnj, dv_cnj_valido, formatar_cnj, ler_data,
    ler_valor, normalizar_cnj, normalizar_ente,
)
from .ocorrencias import DESCARTADO, Ocorrencias, decidir_destino
from .prazo import calcular_prazo

CONCILIADO = "conciliado"
DIVERGENTE = "divergente"
AUSENTE_NO_HUB = "ausente no hub"


@dataclass
class Precatorio:
    processo: str                    # canônico, com máscara
    ente_devedor: str                # nome original do tribunal
    valor_face: Decimal
    apresentado_em: date | None
    prazo_pagamento: date | None     # recalculado
    prazo_no_hub: str | None
    situacao: str
    origem: str                      # ex.: tribunal.csv:2
    alertas: list[str] = field(default_factory=list)


@dataclass
class Divergencia:
    processo: str
    campo: str
    tribunal: str
    hub: str
    decisao: str


@dataclass
class Conciliacao:
    precatorios: dict[str, Precatorio]   # chave: 20 dígitos
    em_duvida: dict[str, str]            # chave: 20 dígitos -> motivo
    divergencias: list[Divergencia]


@dataclass
class _Linha:
    """Uma linha de tribunal.csv, hub.csv ou apresentacoes.json já interpretada."""
    registro: Registro
    digitos: str
    dados: dict
    correcoes: list[str] = field(default_factory=list)
    duvidas: list[str] = field(default_factory=list)
    alertas: list[str] = field(default_factory=list)

    @property
    def origem(self) -> str:
        return f"{self.registro.arquivo}:{self.registro.linha}"


# ---------------------------------------------------------------- interpretação

def _interpretar_processo(registro, coluna, ocorrencias, dv_bloqueante) -> _Linha | None:
    """Lê o número do processo. Sem número válido a linha é descartada."""
    bruto = registro.dados.get(coluna)
    try:
        digitos, sem_mascara = normalizar_cnj(bruto)
    except ErroDeFormato as erro:
        ocorrencias.registrar(registro, str(bruto), DESCARTADO, [f"{erro}; não há como identificar o precatório"])
        return None
    linha = _Linha(registro, digitos, {})
    if sem_mascara:
        linha.correcoes.append(f"número sem máscara ({bruto}) formatado como {formatar_cnj(digitos)}")
    if not dv_cnj_valido(digitos):
        aviso = f"dígito verificador do CNJ inválido (esperado {calcular_dv_cnj(digitos)})"
        if dv_bloqueante:
            linha.duvidas.append(aviso)
        else:
            linha.dados["aviso_dv"] = aviso  # vira alerta só na linha principal do precatório
    if "_erro_colunas" in registro.dados:
        linha.duvidas.append(f"linha com número errado de colunas: {registro.dados['_erro_colunas']}")
    return linha


def _interpretar_valor_face(linha: _Linha, bruto):
    try:
        valor = ler_valor(bruto)
    except ErroDeFormato as erro:
        linha.duvidas.append(f"valor_face: {erro}")
        return
    if valor is None or valor <= 0:
        linha.duvidas.append(f"valor_face ausente ou não positivo: {bruto!r}")
        return
    if isinstance(bruto, str) and "," in bruto:
        linha.correcoes.append(f"valor_face em formato BR ({bruto}) convertido para {valor}")
    linha.dados["valor_face"] = valor


def _interpretar_csv(registros, coluna_processo, coluna_ente, ocorrencias, dv_bloqueante):
    linhas = []
    for registro in registros:
        linha = _interpretar_processo(registro, coluna_processo, ocorrencias, dv_bloqueante)
        if linha is None:
            continue
        ente = registro.dados.get(coluna_ente, "").strip()
        if not ente:
            linha.duvidas.append("ente devedor vazio")
        linha.dados["ente"] = ente
        _interpretar_valor_face(linha, registro.dados.get("valor_face"))
        linhas.append(linha)
    return _separar_repetidos(linhas, ocorrencias)


def _interpretar_apresentacoes(registros, ocorrencias, dv_bloqueante):
    linhas = []
    for registro in registros:
        linha = _interpretar_processo(registro, "processo", ocorrencias, dv_bloqueante)
        if linha is None:
            continue
        try:
            dia, observacao = ler_data(registro.dados.get("apresentado_em"))
            linha.dados["dia"] = dia
            if observacao:
                linha.alertas.append(f"apresentado_em: {observacao}")
        except ErroDeFormato as erro:
            linha.duvidas.append(f"apresentado_em: {erro}")
        linhas.append(linha)
    return _separar_repetidos(linhas, ocorrencias)


def _separar_repetidos(linhas: list[_Linha], ocorrencias: Ocorrencias) -> dict[str, _Linha]:
    """Processo repetido no mesmo arquivo: todas as linhas dele vão para dúvida.

    A primeira segue no fluxo (e por isso o precatório também fica em dúvida);
    as cópias já são registradas aqui, para cada linha ter um único destino.
    """
    por_chave = defaultdict(list)
    for linha in linhas:
        por_chave[linha.digitos].append(linha)
    primeiras = {}
    for digitos, grupo in por_chave.items():
        if len(grupo) > 1:
            onde = ", ".join(str(linha.registro.linha) for linha in grupo)
            for linha in grupo:
                linha.duvidas.append(f"processo repetido no arquivo (linhas {onde})")
            for copia in grupo[1:]:
                _registrar(copia, ocorrencias)
        primeiras[digitos] = grupo[0]
    return primeiras


# ---------------------------------------------------------------- conciliação

def conciliar(tribunal: list[Registro], hub: list[Registro], apresentacoes: list[Registro],
              ocorrencias: Ocorrencias, dv_bloqueante: bool = False) -> Conciliacao:
    linhas_tribunal = _interpretar_csv(tribunal, "numero_processo", "ente_devedor", ocorrencias, dv_bloqueante)
    linhas_hub = _interpretar_csv(hub, "processo", "ente", ocorrencias, dv_bloqueante)
    linhas_apresentacao = _interpretar_apresentacoes(apresentacoes, ocorrencias, dv_bloqueante)

    conciliacao = Conciliacao({}, {}, [])

    chaves = sorted(set(linhas_tribunal) | set(linhas_hub))
    for digitos in chaves:
        t = linhas_tribunal.get(digitos)
        h = linhas_hub.get(digitos)
        a = linhas_apresentacao.get(digitos)
        if t is None:
            _so_no_hub(h, a, conciliacao, ocorrencias)
        elif t.duvidas:
            _tribunal_em_duvida(t, h, a, conciliacao, ocorrencias)
        else:
            _conciliar_um(t, h, a, conciliacao, ocorrencias)

    for digitos, a in linhas_apresentacao.items():
        if digitos in linhas_tribunal or digitos in linhas_hub:
            continue
        _registrar(a, ocorrencias, extra_duvida="processo não consta no tribunal.csv nem no hub.csv")
    return conciliacao


def _conciliar_um(t: _Linha, h: _Linha | None, a: _Linha | None,
                  conciliacao: Conciliacao, ocorrencias: Ocorrencias):
    processo = formatar_cnj(t.digitos)
    precatorio = Precatorio(
        processo=processo,
        ente_devedor=t.dados["ente"],
        valor_face=t.dados["valor_face"],
        apresentado_em=None,
        prazo_pagamento=None,
        prazo_no_hub=None,
        situacao=CONCILIADO if h else AUSENTE_NO_HUB,
        origem=t.origem,
        alertas=list(t.alertas),
    )
    if "aviso_dv" in t.dados:
        precatorio.alertas.append(t.dados["aviso_dv"])
        t.alertas.append(t.dados["aviso_dv"])
    if h is None:
        precatorio.alertas.append("ausente no hub.csv")
    else:
        _comparar_com_hub(precatorio, t, h, conciliacao)

    _definir_apresentacao(precatorio, h, a, conciliacao)

    conciliacao.precatorios[t.digitos] = precatorio
    _registrar(t, ocorrencias)
    if h:
        _registrar(h, ocorrencias, extra_motivo=f"conciliado com {t.origem}")
    if a:
        _registrar(a, ocorrencias)


def _comparar_com_hub(precatorio: Precatorio, t: _Linha, h: _Linha, conciliacao: Conciliacao):
    ente_t, ente_h = t.dados["ente"], h.dados["ente"]
    if normalizar_ente(ente_t) != normalizar_ente(ente_h):
        _divergir(precatorio, h, conciliacao, "ente_devedor", ente_t, ente_h)
    elif ente_t != ente_h:
        h.alertas.append(f"mesmo ente com grafia diferente ({ente_h!r} x {ente_t!r})")

    valor_h = h.dados.get("valor_face")
    if valor_h is not None and valor_h != t.dados["valor_face"]:
        _divergir(precatorio, h, conciliacao, "valor_face", str(t.dados["valor_face"]), str(valor_h))
    if h.duvidas:
        precatorio.alertas.append(f"linha do hub com problema: {'; '.join(h.duvidas)}")


def _divergir(precatorio, h, conciliacao, campo, valor_tribunal, valor_hub):
    precatorio.situacao = DIVERGENTE
    precatorio.alertas.append(f"{campo} diverge do hub ({valor_hub!r}); usado o do tribunal")
    h.correcoes.append(f"{campo} {valor_hub!r} substituído por {valor_tribunal!r} do tribunal")
    conciliacao.divergencias.append(
        Divergencia(precatorio.processo, campo, valor_tribunal, valor_hub, "vale o tribunal"))


def _definir_apresentacao(precatorio: Precatorio, h: _Linha | None, a: _Linha | None,
                          conciliacao: Conciliacao):
    """Data de apresentação vem de apresentacoes.json; o hub só confere."""
    dia_hub = _dia_no_hub(h)
    if a and "dia" in a.dados and not a.duvidas:
        precatorio.apresentado_em = a.dados["dia"]
        if dia_hub and dia_hub != precatorio.apresentado_em:
            precatorio.situacao = DIVERGENTE
            _divergir_simples(precatorio, h, conciliacao, "apresentado_em",
                              precatorio.apresentado_em.isoformat(), dia_hub.isoformat(),
                              "vale apresentacoes.json")
    elif dia_hub:
        precatorio.apresentado_em = dia_hub
        precatorio.alertas.append("sem data válida em apresentacoes.json; usada a do hub.csv")
    else:
        precatorio.alertas.append("sem data de apresentação: prazo não calculado (revisar)")
        return

    precatorio.prazo_pagamento = calcular_prazo(precatorio.apresentado_em)
    if h is None:
        return
    precatorio.prazo_no_hub = h.registro.dados.get("prazo_pagamento") or None
    if precatorio.prazo_no_hub != precatorio.prazo_pagamento.isoformat():
        _divergir_simples(precatorio, h, conciliacao, "prazo_pagamento",
                          precatorio.prazo_pagamento.isoformat(), str(precatorio.prazo_no_hub),
                          "vale o recalculado")


def _divergir_simples(precatorio, h, conciliacao, campo, correto, no_hub, decisao):
    precatorio.alertas.append(f"{campo} no hub ({no_hub}) diferente do correto ({correto})")
    h.correcoes.append(f"{campo} {no_hub} substituído por {correto} ({decisao})")
    conciliacao.divergencias.append(Divergencia(precatorio.processo, campo, correto, no_hub, decisao))


def _dia_no_hub(h: _Linha | None) -> date | None:
    if h is None or not h.registro.dados.get("apresentado_em"):
        return None
    try:
        dia, observacao = ler_data(h.registro.dados["apresentado_em"])
    except ErroDeFormato as erro:
        h.alertas.append(f"apresentado_em ilegível no hub: {erro}")
        return None
    if observacao:
        h.alertas.append(f"apresentado_em: {observacao}")
    return dia


def _so_no_hub(h: _Linha, a: _Linha | None, conciliacao: Conciliacao, ocorrencias: Ocorrencias):
    motivo = "consta só no hub.csv; o tribunal.csv (fonte da verdade) não lista este processo"
    conciliacao.em_duvida[h.digitos] = motivo
    if "aviso_dv" in h.dados:
        h.alertas.append(h.dados["aviso_dv"])
    _conferir_prazo_do_hub(h, a, conciliacao)
    _registrar(h, ocorrencias, extra_duvida=motivo)
    if a:
        _registrar(a, ocorrencias, extra_duvida="precatório em dúvida (só no hub.csv)")


def _conferir_prazo_do_hub(h: _Linha, a: _Linha | None, conciliacao: Conciliacao):
    """Mesmo com o precatório em dúvida, mostra se o prazo do hub está errado."""
    dia = a.dados.get("dia") if a and not a.duvidas else _dia_no_hub(h)
    no_hub = h.registro.dados.get("prazo_pagamento")
    if dia is None or not no_hub:
        return
    correto = calcular_prazo(dia).isoformat()
    if correto != no_hub:
        conciliacao.divergencias.append(Divergencia(
            formatar_cnj(h.digitos), "prazo_pagamento", correto, no_hub,
            "precatório em dúvida; se for confirmado, vale o recalculado"))
        h.alertas.append(f"prazo_pagamento {no_hub} no hub; o correto seria {correto}")


def _tribunal_em_duvida(t, h, a, conciliacao, ocorrencias):
    motivo = "linha do tribunal com problema: " + "; ".join(t.duvidas)
    conciliacao.em_duvida[t.digitos] = motivo
    _registrar(t, ocorrencias)
    if h:
        _registrar(h, ocorrencias, extra_duvida="precatório em dúvida no tribunal.csv")
    if a:
        _registrar(a, ocorrencias, extra_duvida="precatório em dúvida no tribunal.csv")


def _registrar(linha: _Linha, ocorrencias: Ocorrencias, extra_motivo: str | None = None,
               extra_duvida: str | None = None):
    duvidas = linha.duvidas + ([extra_duvida] if extra_duvida else [])
    destino = decidir_destino(duvidas, linha.correcoes)
    motivos = duvidas + linha.correcoes + linha.alertas + ([extra_motivo] if extra_motivo else [])
    ocorrencias.registrar(linha.registro, formatar_cnj(linha.digitos), destino, motivos)
