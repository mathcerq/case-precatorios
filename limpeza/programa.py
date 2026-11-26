"""Fluxo completo: ler, conciliar precatórios, processar pagamentos."""

from pathlib import Path

from .leitura import ler_csv, ler_json
from .ocorrencias import Ocorrencias
from .pagamentos import processar_pagamentos
from .precatorios import conciliar
from .saida import Resultado

COLUNAS_TRIBUNAL = {"numero_processo", "ente_devedor", "valor_face"}
COLUNAS_HUB = {"processo", "ente", "valor_face", "apresentado_em", "prazo_pagamento"}


def executar(entrada: Path, dv_bloqueante: bool = False) -> Resultado:
    """Processa a pasta de entrada e devolve tudo o que vai para a saída.

    Lê todos os pagamentos*.json da pasta: com arquivos de janelas
    sobrepostas, a deduplicação por evento_id junta tudo sem somar duas vezes.
    """
    arquivos_pagamento = sorted(entrada.glob("pagamentos*.json"))
    if not arquivos_pagamento:
        raise FileNotFoundError(f"nenhum pagamentos*.json em {entrada}")

    tribunal, info_tribunal = ler_csv(_exigir(entrada / "tribunal.csv"), COLUNAS_TRIBUNAL)
    hub, info_hub = ler_csv(_exigir(entrada / "hub.csv"), COLUNAS_HUB)
    apresentacoes, info_apresentacoes = ler_json(_exigir(entrada / "apresentacoes.json"))
    pagamentos, infos_pagamento = [], []
    for caminho in arquivos_pagamento:
        registros, info = ler_json(caminho)
        pagamentos += registros
        infos_pagamento.append(info)

    ocorrencias = Ocorrencias()
    conciliacao = conciliar(tribunal, hub, apresentacoes, ocorrencias, dv_bloqueante)
    resultado_pagamentos = processar_pagamentos(pagamentos, conciliacao, ocorrencias)

    todos = tribunal + hub + apresentacoes + pagamentos
    ocorrencias.conferir(todos)  # garante: nenhuma linha sem destino

    infos = [info_tribunal, info_hub, info_apresentacoes, *infos_pagamento]
    linhas_por_arquivo = {info.arquivo: 0 for info in infos}
    for registro in todos:
        linhas_por_arquivo[registro.arquivo] += 1
    return Resultado(infos, linhas_por_arquivo, conciliacao, resultado_pagamentos, ocorrencias)


def _exigir(caminho: Path) -> Path:
    if not caminho.exists():
        raise FileNotFoundError(f"arquivo obrigatório não encontrado: {caminho}")
    return caminho
