# Case precatórios: diagnóstico e limpeza

Análise dos arquivos de integração com o tribunal e um programa que lê os arquivos como vieram e gera uma base confiável, com um relatório do que foi corrigido, descartado ou ficou em dúvida.

- **Diagnóstico, prevenção e dúvidas:** [`DIAGNOSTICO.md`](DIAGNOSTICO.md)
- **Resultado com os dados do case:** [`saida/relatorio.md`](saida/relatorio.md)
- **Arquivos originais (intocados):** `case-candidato/`

## Como rodar

Python 3.10 ou mais recente. O programa usa só a biblioteca padrão; no Windows precisa do `tzdata`, porque o Windows não traz a base de fusos horários.

No Windows (PowerShell ou cmd), sem precisar ativar o ambiente virtual:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt

.venv\Scripts\python -m limpeza --entrada case-candidato/dados --saida saida
.venv\Scripts\python -m pytest
```

No Linux ou macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt

.venv/bin/python -m limpeza --entrada case-candidato/dados --saida saida
.venv/bin/python -m pytest
```

Chamar o Python de dentro do `.venv` evita o `activate`, que o PowerShell bloqueia por padrão ("a execução de scripts foi desabilitada neste sistema").

Opções: `--dv-bloqueante` manda para dúvida os processos com dígito verificador CNJ inválido (o padrão é só alertar, porque os números do case são fictícios e todos falham).

A pasta de entrada precisa ter `tribunal.csv`, `hub.csv`, `apresentacoes.json` e um ou mais `pagamentos*.json`. Vários arquivos de pagamento com janelas sobrepostas são deduplicados por `evento_id`; rodar de novo dá exatamente a mesma saída.

## O que sai em `saida/`

| Arquivo | Conteúdo |
|---|---|
| `relatorio.md` | relatório legível: arquivos lidos, contagens, total por precatório, divergências, cada correção, descarte e dúvida com motivo |
| `precatorios.csv` | precatórios conciliados, com prazo recalculado e prazo que estava no hub |
| `pagamentos_validos.csv` | eventos aceitos ou corrigidos, com valor com sinal (estorno negativo) |
| `total_por_processo.csv` | total pago, % do valor de face, eventos e valor em dúvida |
| `eventos_em_duvida.csv`, `precatorios_em_duvida.csv` | o que precisa de revisão humana |
| `divergencias.csv` | tribunal x hub |
| `ocorrencias.csv` | toda linha de entrada com arquivo, linha, destino e motivo |
| `base.json` | tudo acima num arquivo só |

## Estrutura

```
limpeza/
  __main__.py      linha de comando
  programa.py      fluxo: ler, conciliar, processar pagamentos
  leitura.py       CSV/JSON com detecção de codificação e separador, guardando a linha
  normalizacao.py  número CNJ (+ DV), ente, valor (Decimal), data (com fuso)
  prazo.py         regra do 2 de abril (DIA_DE_CORTE)
  ocorrencias.py   destino de cada linha: aceito, corrigido, descartado, dúvida
  precatorios.py   conciliação tribunal x hub x apresentações
  pagamentos.py    deduplicação, validação, total pago
  saida.py         CSV, JSON e relatório
tests/             pytest: regras arriscadas e o case completo
sql/               migração do banco e upsert idempotente (testados em PostgreSQL 16)
analise/           análise inicial e scripts de inspeção usados antes do código
```

## Principais decisões

- `tribunal.csv` é a fonte da verdade para ente e valor de face; `apresentacoes.json` para a data de apresentação; o hub só é comparado.
- Toda linha de entrada recebe um destino explícito; o programa falha se alguma ficar sem destino.
- Dinheiro sempre em `Decimal` (o JSON é lido com `parse_float=Decimal`).
- Deduplicação por `evento_id` antes da validação: vence o `atualizado_em` mais novo; se a versão vencedora for inválida, vai para dúvida.
- Estorno com valor positivo subtrai. Valor negativo, nulo, processo vazio ou desconhecido e pagamento antes da apresentação vão para dúvida e não entram no total.
- Datas com horário são convertidas para `America/Sao_Paulo` antes de pegar o dia.

## Uso de IA

Usei o Claude Code (Claude Opus 5.5) como par de programação, em etapas com pausas para eu revisar (o prompt que usei está em [`PROMPT_CLAUDE_CODE.md`](PROMPT_CLAUDE_CODE.md)):

1. **Análise antes de código.** Pedi a inspeção byte a byte dos arquivos e o cruzamento entre eles. A IA montou a tabela de problemas, a conta do total pago e propôs uma decisão para cada ponto em aberto; eu revisei e aprovei (ev-001 em dúvida, DV como alerta, tribunal como fonte da verdade, 0056789 em dúvida).
2. **Estrutura e regras antes de implementar.** Aprovei os módulos e a tabela de regras de decisão antes do código.
3. **Implementação por partes**, rodando cada módulo com os dados reais e com um commit por parte.

Como conferi o que ela produziu:

- Os números da análise (totais, prazos, divergências) foram calculados antes de existir o programa; depois conferi que o programa chega nos mesmos valores, e isso virou teste (`tests/test_case_completo.py`).
- O algoritmo do dígito verificador foi conferido com um número de processo real do CNJ, não só com o próprio código.
- Os testes acharam um bug real: registros de um JSON compacto (todos na linha 1) eram confundidos. Está corrigido e com teste.
- O SQL foi executado num PostgreSQL de verdade (`sql/testar_migracao.mjs`), a partir do `schema.sql` original.
- Um teste confere o hash dos arquivos originais, e o primeiro commit contém só eles.
- Li o `DIAGNOSTICO.md` inteiro e o código, rodei o programa e os testes no meu computador e comparei a saída com os arquivos originais linha a linha (por exemplo, `hub.csv` ao lado de `saida/ocorrencias.csv`, conferindo o destino e o motivo de cada linha). Não encontrei nada que precisasse mudar na análise nem no programa.
- Rodar no meu Windows mostrou um problema nas instruções: o PowerShell bloqueia o `activate` do ambiente virtual. Troquei o "Como rodar" para chamar o Python de dentro do `.venv`, o que funciona sem mudar configuração do sistema.
