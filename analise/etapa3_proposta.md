# Etapa 3: proposta de módulos e regras de decisão (para revisão)

Decisões já aprovadas na Etapa 1: ev-001 vai para dúvida, DV inválido é só alerta, tribunal é a fonte da verdade com marcação "divergente", 0067890 entra com alerta, estorno positivo subtrai, pagamento negativo vai para dúvida, `saida/` versionada.

## Estrutura de módulos

```
limpeza/
  __main__.py       linha de comando: python -m limpeza --entrada ... --saida ...
  leitura.py        ler CSV (detecta codificação e separador) e JSON, guardando a linha de origem
  normalizacao.py   número CNJ (canônico + DV), nome do ente, valor (Decimal), data (ISO, DD/MM/AAAA, com fuso)
  prazo.py          dia em Brasília + regra do 2 de abril
  ocorrencias.py    registro do destino de cada linha (aceito, corrigido, descartado, duvida) e o motivo
  precatorios.py    concilia tribunal x hub x apresentações
  pagamentos.py     deduplica, valida e totaliza
  saida.py          grava CSV/JSON e o relatorio.md
tests/
```

Uma função pequena por regra, sem classes além de `dataclass` para os registros. Fluxo em `__main__.py`: ler, conciliar precatórios, processar pagamentos, gravar saídas.

## Detalhes de leitura

- **Codificação**: tenta `utf-8-sig` (aceita BOM). Se falhar, usa `cp1252` e registra uma ocorrência dizendo que o arquivo não estava em UTF-8. Não uso `chardet` para não ter dependência: com só duas candidatas reais (UTF-8 ou Excel do Windows), tentar e cair para a outra é suficiente e explicável.
- **Separador**: conta `;` e `,` no cabeçalho e fica com o que aparece mais. (O `csv.Sniffer` também serviria, mas contar no cabeçalho é mais fácil de explicar e não erra com vírgula decimal nos dados.)
- **Valor**: número JSON vira `Decimal(str(x))` (evita `Decimal(0.1)` com lixo de float). Texto com vírgula é lido como BR (`2.500,50`), texto só com ponto como decimal (`2500.50`).
- **Data**: `AAAA-MM-DD`, `DD/MM/AAAA` ou data-hora ISO com fuso (`Z` ou `-03:00`). Data-hora é convertida para `America/Sao_Paulo` antes de pegar o dia. Data-hora sem fuso é assumida como horário de Brasília e registrada como alerta.
- **CNJ**: remove tudo que não é dígito; tem que sobrar 20 dígitos. Canônico com máscara (`NNNNNNN-DD.AAAA.J.TR.OOOO`), comparação pelos 20 dígitos.
- **Ente**: comparação por chave normalizada (sem acento, maiúsculas, espaços colapsados). A saída mantém o nome original do tribunal.

## Regras de decisão: precatórios

Chave: os 20 dígitos do CNJ. Fonte da verdade: `tribunal.csv` para ente e valor de face, `apresentacoes.json` para a data de apresentação, `hub.csv` só para comparação.

| Situação | Destino | Exemplo nos dados |
|---|---|---|
| Igual no tribunal e no hub (após normalizar) | aceito | 0034567 |
| Só a grafia difere (máscara, acento, caixa) | aceito, com nota da normalização | 0012345 (ente), 0023456 (máscara) |
| Valor de face ou ente diferentes | aceito com os dados do tribunal, status **divergente**, listado no relatório | 0023456 (30.000 x 31.000), 0045678 (União x Santos) |
| Só no tribunal | aceito, alerta "ausente no hub" | 0067890 |
| Só no hub | **dúvida** (ver nota abaixo) | 0056789 |
| CNJ sem 20 dígitos | descartado (não há como identificar) | nenhum |
| DV inválido | alerta, não bloqueia | todos |
| Sem data de apresentação | aceito, prazo em dúvida | nenhum |
| Prazo recalculado diferente do hub | divergência listada (vale o recalculado) | 0012345, 0056789 |

**Nota sobre 0056789**: na Etapa 1 eu não deixei uma sugestão clara para ele. Proponho dúvida: o tribunal (fonte da verdade) não o lista, o único pagamento dele é o -200, e "Estado de São Paulo" num processo da Justiça Federal (J=4, TR=03) é incomum (isso é hipótese, não evidência). Com dúvida, ele fica fora da base confiável e aparece na lista de revisão humana. Se preferir "aceito com alerta", é uma linha para mudar.

## Regras de decisão: pagamentos

Ordem: **primeiro deduplica, depois valida a versão vencedora**. Se a versão mais nova for inválida, o evento vai para dúvida (não volto para a versão antiga, porque o tribunal a substituiu).

| Situação | Destino | Exemplo |
|---|---|---|
| Mesmo `evento_id`, conteúdo idêntico | a cópia é descartada: "duplicata exata" | ev-002 (L26) |
| Mesmo `evento_id`, `atualizado_em` mais novo | a versão antiga é descartada: "substituída pela versão de X" | ev-001 (L2) |
| Mesmo `evento_id`, mesmo `atualizado_em`, conteúdo diferente | dúvida (as duas versões) | nenhum |
| Processo vazio | dúvida | ev-010 |
| Processo sem máscara | corrigido | ev-005 |
| Processo fora da base confiável (ou em dúvida) | dúvida | ev-009 (0056789) |
| Valor nulo ou ilegível | dúvida | ev-004 |
| Valor texto BR | corrigido | ev-002 |
| Valor <= 0 | dúvida | ev-009 |
| Data DD/MM/AAAA | corrigido | ev-002 |
| Data ilegível | dúvida | nenhum |
| `tipo = estorno` (valor positivo) | aceito, subtrai do total | ev-007 |
| Tipo desconhecido | dúvida | nenhum |
| Pagamento antes da apresentação | dúvida | ev-001 |
| Precatório "divergente" | aceito (o pagamento em si está ok) | ev-008 |
| Total pago maior que o valor de face | alerta no processo | nenhum |

Um evento pode ser corrigido em mais de um campo (ev-002: valor e data). O motivo lista todos.

**Total pago** = soma dos pagamentos aceitos/corrigidos menos a soma dos estornos aceitos. Eventos em dúvida não entram no total, mas o relatório mostra quanto está em dúvida por processo.

**Idempotência**: o programa não acumula estado entre execuções. Ele lê todos os `pagamentos*.json` da pasta de entrada e deduplica por `evento_id` no conjunto. Rodar duas vezes, ou com vários arquivos de janelas sobrepostas, dá o mesmo resultado. Os testes vão provar isso.

## Resultado esperado com os dados do case

| Processo | Total pago |
|---|---|
| 0012345 | 2.500,50 (ev-001, 15.500, em dúvida) |
| 0023456 | 9.200,00 |
| 0034567 | 0,00 |
| 0045678 | 3.000,00 |
| 0067890 | 4.000,00 |
| 0056789 | fora da base (dúvida) |

## Saídas em `saida/`

- `precatorios.csv`: processo canônico, ente (original do tribunal), valor de face, apresentado em (dia em Brasília), prazo recalculado, prazo no hub, status, alertas
- `pagamentos_validos.csv`: eventos aceitos/corrigidos, valor com sinal
- `total_por_processo.csv`: total pago, total em dúvida, % do valor de face
- `ocorrencias.csv`: toda linha de entrada com arquivo, linha, destino e motivo
- `base.json`: tudo acima num só arquivo
- `relatorio.md`: contagens por destino, lista de correções, descartes e dúvidas com motivo, divergências tribunal x hub
