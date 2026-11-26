"""Gravação da base limpa (CSV e JSON) e do relatório em Markdown.

Nada aqui tem data/hora de geração: rodar de novo com a mesma entrada gera
arquivos idênticos, o que facilita conferir (git diff) que nada mudou.
"""

import csv
import json
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from .leitura import InfoArquivo
from .normalizacao import formatar_cnj
from .ocorrencias import ACEITO, CORRIGIDO, DESCARTADO, DESTINOS, DUVIDA, Ocorrencias
from .pagamentos import ResultadoPagamentos
from .precatorios import Conciliacao

CENTAVOS = Decimal("0.01")


@dataclass
class Resultado:
    arquivos: list[InfoArquivo]
    linhas_por_arquivo: dict[str, int]
    conciliacao: Conciliacao
    pagamentos: ResultadoPagamentos
    ocorrencias: Ocorrencias


def gravar_tudo(resultado: Resultado, pasta: Path):
    pasta.mkdir(parents=True, exist_ok=True)
    tabelas = montar_tabelas(resultado)
    for nome, linhas in tabelas.items():
        gravar_csv(pasta / f"{nome}.csv", linhas)
    texto_json = json.dumps(tabelas, ensure_ascii=False, indent=2)
    (pasta / "base.json").write_text(texto_json + "\n", encoding="utf-8", newline="\n")
    (pasta / "relatorio.md").write_text(montar_relatorio(resultado), encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- tabelas

def montar_tabelas(resultado: Resultado) -> dict[str, list[dict]]:
    conciliacao, pagamentos = resultado.conciliacao, resultado.pagamentos
    precatorios = sorted(conciliacao.precatorios.values(), key=lambda p: p.processo)
    return {
        "precatorios": [{
            "processo": p.processo,
            "ente_devedor": p.ente_devedor,
            "valor_face": _dinheiro(p.valor_face),
            "apresentado_em": _data(p.apresentado_em),
            "prazo_pagamento": _data(p.prazo_pagamento),
            "prazo_no_hub": p.prazo_no_hub or "",
            "situacao": p.situacao,
            "origem": p.origem,
            "alertas": "; ".join(p.alertas),
        } for p in precatorios],
        "precatorios_em_duvida": [
            {"processo": formatar_cnj(d), "motivo": m} for d, m in sorted(conciliacao.em_duvida.items())
        ],
        "pagamentos_validos": [{
            "evento_id": p.evento_id,
            "processo": p.processo,
            "tipo": p.tipo,
            "valor": _dinheiro(p.valor),
            "valor_com_sinal": _dinheiro(p.valor_com_sinal),
            "data_pagamento": _data(p.data_pagamento),
            "atualizado_em": p.atualizado_em,
            "destino": p.destino,
            "origem": p.origem,
        } for p in pagamentos.validos],
        "eventos_em_duvida": [{
            "evento_id": e.evento_id,
            "processo": e.processo,
            "valor": _dinheiro(e.valor),
            "origem": e.origem,
            "motivos": "; ".join(e.motivos),
        } for e in pagamentos.em_duvida],
        "total_por_processo": [{
            "processo": t.processo,
            "ente_devedor": conciliacao.precatorios[_chave(t.processo)].ente_devedor,
            "valor_face": _dinheiro(t.valor_face),
            "total_pago": _dinheiro(t.total_pago),
            "percentual_pago": str(t.percentual_pago),
            "pagamentos": t.pagamentos,
            "estornos": t.estornos,
            "eventos_em_duvida": t.eventos_em_duvida,
            "valor_em_duvida": _dinheiro(t.valor_em_duvida),
            "prazo_pagamento": _data(conciliacao.precatorios[_chave(t.processo)].prazo_pagamento),
            "alertas": "; ".join(t.alertas),
        } for t in pagamentos.totais.values()],
        "divergencias": [{
            "processo": d.processo, "campo": d.campo, "correto": d.tribunal,
            "no_hub": d.hub, "decisao": d.decisao,
        } for d in conciliacao.divergencias],
        "ocorrencias": [{
            "arquivo": o.arquivo, "linha": o.linha, "chave": o.chave,
            "destino": o.destino, "motivos": "; ".join(o.motivos),
        } for o in _ocorrencias_ordenadas(resultado.ocorrencias)],
    }


def gravar_csv(caminho: Path, linhas: list[dict]):
    """CSV em UTF-8, vírgula e ponto decimal: o que a documentação do tribunal pede."""
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        if not linhas:
            return
        escritor = csv.DictWriter(arquivo, fieldnames=list(linhas[0]), lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(linhas)


# ---------------------------------------------------------------- relatório

def montar_relatorio(resultado: Resultado) -> str:
    partes = [
        "# Relatório da limpeza\n",
        "Gerado por `python -m limpeza`. Os arquivos originais não foram alterados.\n",
        _secao_arquivos(resultado),
        _secao_resumo(resultado),
        _secao_totais(resultado),
        _secao_divergencias(resultado),
        _secao_ocorrencias(resultado, DUVIDA, "Dúvidas (revisão humana, fora da base e do total)"),
        _secao_ocorrencias(resultado, CORRIGIDO, "Correções"),
        _secao_ocorrencias(resultado, DESCARTADO, "Descartes"),
        _secao_alertas(resultado),
    ]
    return "\n".join(partes)


def _secao_arquivos(resultado: Resultado) -> str:
    linhas = ["## Arquivos lidos\n", "| Arquivo | Registros | Codificação | Separador | Observações |", "|---|---|---|---|---|"]
    for info in resultado.arquivos:
        separador = {",": "vírgula", ";": "ponto e vírgula", "\t": "tab"}.get(info.separador, "(JSON)")
        linhas.append(f"| {info.arquivo} | {resultado.linhas_por_arquivo[info.arquivo]} | "
                      f"{info.codificacao} | {separador} | {_celula('; '.join(info.observacoes))} |")
    return "\n".join(linhas) + "\n"


def _secao_resumo(resultado: Resultado) -> str:
    conciliacao, pagamentos = resultado.conciliacao, resultado.pagamentos
    situacoes = Counter(p.situacao for p in conciliacao.precatorios.values())
    total_pago = sum((t.total_pago for t in pagamentos.totais.values()), Decimal("0"))
    valor_em_duvida = sum((e.valor for e in pagamentos.em_duvida if e.valor), Decimal("0"))
    sem_valor = sum(1 for e in pagamentos.em_duvida if e.valor is None)

    linhas = ["## Resumo\n"]
    linhas.append(f"- Precatórios na base: **{len(conciliacao.precatorios)}** "
                  f"({', '.join(f'{n} {s}' for s, n in sorted(situacoes.items()))}); "
                  f"em dúvida: **{len(conciliacao.em_duvida)}**")
    linhas.append(f"- Pagamentos válidos: **{len(pagamentos.validos)}**; eventos em dúvida: "
                  f"**{len(pagamentos.em_duvida)}** (somam {_reais(valor_em_duvida)}"
                  + (f", mais {sem_valor} sem valor" if sem_valor else "") + ")")
    linhas.append(f"- Total pago na base: **{_reais(total_pago)}**")
    linhas.append(f"- Divergências tribunal x hub: **{len(conciliacao.divergencias)}**\n")

    linhas += ["| Arquivo | " + " | ".join(DESTINOS) + " | Total |", "|---|" + "---|" * (len(DESTINOS) + 1)]
    contagem = Counter((o.arquivo, o.destino) for o in resultado.ocorrencias.itens)
    for info in resultado.arquivos:
        numeros = [contagem[(info.arquivo, d)] for d in DESTINOS]
        linhas.append(f"| {info.arquivo} | " + " | ".join(map(str, numeros)) + f" | {sum(numeros)} |")
    return "\n".join(linhas) + "\n"


def _secao_totais(resultado: Resultado) -> str:
    conciliacao = resultado.conciliacao
    linhas = ["## Total pago por precatório\n",
              "| Processo | Ente devedor | Valor de face | Total pago | % pago | Em dúvida | Prazo | Situação | Alertas |",
              "|---|---|---|---|---|---|---|---|---|"]
    for t in resultado.pagamentos.totais.values():
        p = conciliacao.precatorios[_chave(t.processo)]
        em_duvida = _descrever_duvidas(t.processo, resultado)
        linhas.append(f"| {t.processo} | {p.ente_devedor} | {_reais(t.valor_face)} | {_reais(t.total_pago)} | "
                      f"{str(t.percentual_pago).replace('.', ',')}% | {em_duvida} | {_data_br(p.prazo_pagamento)} | {p.situacao} | "
                      f"{_celula('; '.join(t.alertas))} |")
    for digitos, motivo in sorted(conciliacao.em_duvida.items()):
        linhas.append(f"| {formatar_cnj(digitos)} | | | fora da base | | | | dúvida | {_celula(motivo)} |")
    return "\n".join(linhas) + "\n"


def _secao_divergencias(resultado: Resultado) -> str:
    linhas = ["## Divergências tribunal x hub\n",
              "| Processo | Campo | Correto | No hub | Decisão |", "|---|---|---|---|---|"]
    for d in resultado.conciliacao.divergencias:
        linhas.append(f"| {d.processo} | {d.campo} | {_celula(d.tribunal)} | {_celula(d.hub)} | {d.decisao} |")
    if not resultado.conciliacao.divergencias:
        linhas.append("| (nenhuma) | | | | |")
    return "\n".join(linhas) + "\n"


def _secao_ocorrencias(resultado: Resultado, destino: str, titulo: str) -> str:
    itens = [o for o in _ocorrencias_ordenadas(resultado.ocorrencias) if o.destino == destino]
    linhas = [f"## {titulo} ({len(itens)})\n", "| Onde | Chave | Motivo |", "|---|---|---|"]
    for o in itens:
        linhas.append(f"| {o.arquivo}:{o.linha} | {o.chave} | {_celula('; '.join(o.motivos))} |")
    if not itens:
        linhas.append("| (nenhuma) | | |")
    return "\n".join(linhas) + "\n"


def _secao_alertas(resultado: Resultado) -> str:
    itens = [o for o in _ocorrencias_ordenadas(resultado.ocorrencias) if o.destino == ACEITO and o.motivos]
    linhas = [f"## Aceitos com observação ({len(itens)})\n", "| Onde | Chave | Observação |", "|---|---|---|"]
    for o in itens:
        linhas.append(f"| {o.arquivo}:{o.linha} | {o.chave} | {_celula('; '.join(o.motivos))} |")
    return "\n".join(linhas) + "\n"


# ---------------------------------------------------------------- formatação

def _descrever_duvidas(processo: str, resultado: Resultado) -> str:
    eventos = [e for e in resultado.pagamentos.em_duvida if e.processo == processo]
    return "; ".join(f"{e.evento_id} ({_reais(e.valor) if e.valor is not None else 'sem valor'})"
                     for e in eventos)


def _ocorrencias_ordenadas(ocorrencias: Ocorrencias):
    """Na ordem em que os arquivos foram lidos e, dentro de cada um, por linha."""
    ordem_dos_arquivos = {}
    for o in ocorrencias.itens:
        ordem_dos_arquivos.setdefault(o.arquivo, len(ordem_dos_arquivos))
    return sorted(ocorrencias.itens, key=lambda o: (ordem_dos_arquivos[o.arquivo], o.posicao))


def _dinheiro(valor: Decimal | None) -> str:
    return "" if valor is None else str(valor.quantize(CENTAVOS))


def _reais(valor: Decimal) -> str:
    """R$ no formato brasileiro, só para o relatório legível."""
    texto = f"{valor.quantize(CENTAVOS):,.2f}"  # 2,500.50
    return "R$ " + texto.replace(",", "_").replace(".", ",").replace("_", ".")


def _data(dia: date | None) -> str:
    return dia.isoformat() if dia else ""


def _data_br(dia: date | None) -> str:
    return dia.strftime("%d/%m/%Y") if dia else ""


def _celula(texto: str) -> str:
    return texto.replace("|", "\\|").replace("\n", " ")


def _chave(processo: str) -> str:
    return "".join(c for c in processo if c.isdigit())
