"""Linha de comando: python -m limpeza --entrada case-candidato/dados --saida saida"""

import argparse
import sys
from pathlib import Path

from .ocorrencias import DESTINOS
from .programa import executar
from .saida import gravar_tudo


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m limpeza", description=__doc__)
    parser.add_argument("--entrada", type=Path, default=Path("case-candidato/dados"),
                        help="pasta com tribunal.csv, hub.csv, apresentacoes.json e pagamentos*.json")
    parser.add_argument("--saida", type=Path, default=Path("saida"),
                        help="pasta onde gravar a base limpa e o relatório")
    parser.add_argument("--dv-bloqueante", action="store_true",
                        help="processo com dígito verificador CNJ inválido vai para dúvida (padrão: só alerta)")
    args = parser.parse_args(argumentos)

    try:
        resultado = executar(args.entrada, args.dv_bloqueante)
    except (FileNotFoundError, ValueError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 1
    gravar_tudo(resultado, args.saida)

    contagem = {d: len(resultado.ocorrencias.do_destino(d)) for d in DESTINOS}
    print(f"linhas lidas: {len(resultado.ocorrencias.itens)} | "
          + " | ".join(f"{d}: {n}" for d, n in contagem.items()))
    print(f"precatórios na base: {len(resultado.conciliacao.precatorios)} | "
          f"em dúvida: {len(resultado.conciliacao.em_duvida)}")
    print(f"saída gravada em {args.saida}/ (veja relatorio.md)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
