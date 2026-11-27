Você vai me ajudar a resolver um case técnico de processo seletivo para engenharia de software júnior. Eu vou apresentar esse trabalho numa entrevista técnica. Então eu preciso ENTENDER e conseguir defender cada decisão. Trabalhe comigo em etapas, explique o raciocínio e pare para eu revisar nos pontos marcados com [PAUSA].

## Contexto

Os arquivos do case estão na pasta `case-candidato/`:
- `ENUNCIADO.md`: o que a empresa pede (leia primeiro e inteiro)
- `DOCUMENTACAO_TRIBUNAL.md`: leiaute "oficial" dos arquivos
- `schema.sql`: esquema atual do banco
- `dados/pagamentos.json`, `dados/tribunal.csv`, `dados/hub.csv`, `dados/apresentacoes.json`

REGRA ABSOLUTA: os arquivos originais em `case-candidato/` nunca podem ser alterados. Tudo que for gerado vai para outras pastas.

## Entregáveis (do enunciado)

1. `DIAGNOSTICO.md` com: diagnóstico (problemas ordenados do mais grave para o menos grave, cada um com evidência exata de arquivo + registro/linha, impacto para o negócio e se é causa ou consequência de outro problema), propostas de prevenção (processo, script de importação e banco, com SQL quando envolver banco) e dúvidas para o tribunal e para a operação.
2. Programa de limpeza em Python 3.10+ que lê os arquivos como vieram e gera uma base confiável + um relatório do que foi corrigido, descartado ou ficou em dúvida, e por quê.
3. Testes (pytest) para as regras mais arriscadas.
4. `README.md` curto: como rodar e como usei IA e como conferi o que ela produziu (vou escrever essa parte com você no final, com base no que realmente aconteceu).
5. Repositório Git com histórico de commits que mostre a evolução do trabalho.

## Etapa 1: Análise (sem escrever código de produção ainda)

Leia todos os arquivos byte a byte quando necessário (codificação, separador, BOM, quebras de linha). Pode usar scripts rápidos de inspeção, mas não altere os originais. Cruze os 4 arquivos entre si e contra a documentação, o schema e as regras do enunciado.

Pontos que eu já suspeito, mas que você deve CONFIRMAR com evidência ou descartar (a lista não é completa, procure mais):
- `tribunal.csv` diverge da documentação: separador, codificação (parece Latin-1, provavelmente o Excel do operador re-salvou) e formato numérico. Isso é causa ou consequência do passo 3 do fluxo?
- Divergências de conteúdo entre `tribunal.csv` e `hub.csv`: processos que existem só de um lado, valor de face diferente, ente devedor diferente, nome do ente escrito de formas diferentes, número CNJ com e sem máscara.
- `pagamentos.json`: evento_id repetido (idêntico e com valor corrigido e `atualizado_em` mais novo), valor como texto em formato brasileiro, data em DD/MM/AAAA, valor nulo, valor negativo, processo vazio, processo sem máscara, tipo "estorno" (a documentação diz que é sempre "pagamento"), pagamento para processo que não existe no hub, pagamento anterior à data de apresentação.
- Processo: o arquivo diário traz os últimos 7 dias e o script SOMA. Qual o efeito disso ao longo de uma semana? E do operador rodar de novo após falha no meio?
- Prazo de pagamento no `hub.csv`: recalcule pela regra do enunciado (apresentado até 2 de abril inclusive => 31/12 do ano seguinte; depois => 31/12 do ano subsequente ao seguinte) e compare. Atenção aos casos de borda: exatamente 2 de abril, datas com horário e fuso (converter para horário de Brasília antes de pegar a data), 29 de fevereiro.
- Validar o dígito verificador do número CNJ (módulo 97, Resolução CNJ 65/2008), não só o formato.
- `schema.sql`: `CHAR(20)` para um número que formatado tem 25 caracteres, falta de UNIQUE em `evento_id`, CHECK `valor > 0` convivendo com tipo estorno, ausência de colunas de apresentação/prazo/atualizado_em, nenhum lugar para registrar eventos rejeitados.

Para cada problema, monte uma tabela com: id, título, evidência (arquivo:linha ou registro), impacto concreto (se possível em R$ ou em dias de prazo), causa ou consequência (e de qual), gravidade. Calcule o "total pago" por processo do jeito que o sistema atual calcularia vs. o valor correto, porque isso mostra o tamanho do erro.

[PAUSA] Me mostre a tabela e as contas antes de seguir. Eu vou revisar e discordar do que achar errado.

## Etapa 2: Setup do repositório

- `git init`, `.gitignore` para Python, estrutura simples, por exemplo:
  - `case-candidato/` (originais, intocados)
  - `limpeza/` (pacote Python)
  - `tests/`
  - `saida/` (base limpa e relatório gerados; decida comigo se versiona ou não)
- Commit inicial só com os arquivos originais do case, para provar que não foram alterados.
- Commits pequenos e com mensagens claras em português ao longo de todo o trabalho (ex.: "adiciona normalização do número CNJ com validação do DV"). Não faça um commit gigante no final.

## Etapa 3: Programa de limpeza

Requisitos:
- Python 3.10+, só biblioteca padrão se der (csv, json, decimal, datetime, zoneinfo). Se precisar de dependência, justifique.
- Dinheiro sempre em `Decimal`, nunca float.
- Leitura robusta: detectar codificação e separador do CSV em vez de assumir; aceitar valor numérico ou texto BR; aceitar data ISO, DD/MM/AAAA e data-hora com fuso.
- Normalizar o número CNJ para um formato canônico e validar o DV.
- Normalizar nome do ente para comparação (sem acento, caixa, espaços), mas manter o nome original na saída.
- Deduplicação de eventos por `evento_id`, ficando com a versão de `atualizado_em` mais recente. Idempotência: rodar duas vezes com o mesmo arquivo, ou com arquivos de janelas de 7 dias sobrepostas, deve dar o mesmo resultado.
- Estorno subtrai do total pago (confirmar comigo a interpretação).
- Recalcular o prazo de pagamento com a regra correta, usando a data no fuso America/Sao_Paulo.
- Toda linha de entrada tem um destino explícito: aceita, corrigida (dizendo o que mudou), descartada (dizendo o motivo) ou em dúvida (vai para revisão humana, não entra no total). Nada é ignorado em silêncio, que é justamente um dos problemas do processo atual.
- Saídas: base limpa (CSV e/ou JSON: precatórios conciliados, pagamentos válidos, total pago por processo, prazo recalculado) e um relatório legível (Markdown) com contagens e a lista de cada correção/descarte/dúvida com o motivo, além das divergências tribunal x hub.
- Entrada por linha de comando, ex.: `python -m limpeza --entrada case-candidato/dados --saida saida`.
- Código simples e legível, funções pequenas, nomes em português, sem over-engineering. Eu preciso conseguir mexer nele ao vivo na entrevista.

[PAUSA] Antes de implementar, me mostre a estrutura de módulos e as regras de decisão (o que corrige, o que descarta, o que vai para dúvida). Depois implemente por partes, rodando a cada parte.

## Etapa 4: Testes

pytest, focado nas regras arriscadas, por exemplo:
- prazo em 02/04 vs 03/04, horário com fuso perto da meia-noite, data UTC que vira o dia anterior em Brasília, 29/02
- dígito verificador do CNJ válido e inválido, número com e sem máscara
- parse de valor "2.500,50", 1200.0, null, negativo
- deduplicação por evento_id com versão mais nova vencendo, e idempotência (processar duas vezes = mesmo resultado)
- leitura do CSV em Latin-1 com ponto e vírgula
- estorno subtraindo do total

Rode os testes e mostre o resultado.

## Etapa 5: DIAGNOSTICO.md completo

Seções: Resumo executivo (5 linhas para um gestor), Diagnóstico (do mais grave ao menos grave), Prevenção (processo, script de importação, banco), Dúvidas (separadas em "para o tribunal" e "para a operação").

Na prevenção de banco, escreva SQL de migração real em cima do `schema.sql` atual (ex.: ajuste do tipo do número do processo, UNIQUE em evento_id ou upsert com `ON CONFLICT ... DO UPDATE` condicionado a atualizado_em, CHECK coerente com estorno, colunas de apresentação e prazo, tabela de eventos rejeitados/quarentena, tabela de controle de arquivos importados). Explique o porquê de cada mudança.

Na prevenção de processo, pense em: parar de abrir o CSV no Excel, importação idempotente e transacional, alerta quando um evento é rejeitado, conciliação automática tribunal x hub, comparar por chave normalizada em vez de texto exato.

## Estilo de escrita (importante)

- Português do Brasil, tom direto, de um dev júnior que pensou no problema. Nada de texto inflado ou genérico.
- NÃO use travessão (—) em nenhum texto, código, comentário ou commit. Use vírgula, dois pontos ou parênteses.
- Não invente evidências. Se algo é uma hipótese, escreva que é hipótese e coloque nas dúvidas.

