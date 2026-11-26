# Etapa 1: análise (rascunho para revisão)

Nada em `case-candidato/` foi alterado. Os scripts de inspeção usados estão em `analise/inspecao/` (rodar a partir da raiz do projeto).

## 1. O que os bytes mostram

| Arquivo | Codificação | BOM | Quebra de linha | Separador | Observação |
|---|---|---|---|---|---|
| `tribunal.csv` | **não é UTF-8** (byte `0xED` = "í" e `0xE3` = "ã" em Latin-1/cp1252; decodificar como UTF-8 falha na posição 72) | não | CRLF, sem quebra no final | **`;`** | valores `45.000,00` (formato BR) |
| `hub.csv` | UTF-8 | não | LF | `,` | valores `45000.00` |
| `pagamentos.json` | ASCII/UTF-8 | não | CRLF | (JSON) | 13 objetos |
| `apresentacoes.json` | ASCII/UTF-8 | não | CRLF | (JSON) | 6 objetos |

Latin-1 e cp1252 dão o mesmo resultado para esses bytes, então não dá para distinguir pelos dados. O Excel no Windows em português grava em cp1252, com `;` e vírgula decimal: as três divergências batem com o padrão do Excel pt-BR.

## 2. Contas de apoio

### 2.1 Dígito verificador CNJ (módulo 97, ISO 7064)

Algoritmo conferido com um número real (`0003741-14.2019.2.00.0000`, processo do próprio CNJ): passa. **Todos os 7 números do case têm DV inválido**:

| Número | DV no arquivo | DV calculado |
|---|---|---|
| 0012345-10.2019.8.26.0053 | 10 | 72 |
| 0023456-21.2020.8.26.0053 | 21 | 19 |
| 0034567-32.2018.8.26.0405 | 32 | 79 |
| 0045678-43.2021.5.02.0011 | 43 | 91 |
| 0056789-54.2017.4.03.6100 | 54 | 37 |
| 0067890-65.2016.8.26.0053 | 65 | 35 |

O enunciado diz que os processos são fictícios (os DVs seguem a sequência 10, 21, 32, 43, 54, 65). Se a limpeza descartar DV inválido, a base sai vazia. Proposta: validar e reportar como alerta, com uma opção para tornar bloqueante em produção.

### 2.2 Prazo de pagamento recalculado

Regra: data de apresentação no fuso de Brasília; até 2/abr inclusive => 31/12 do ano seguinte; depois => 31/12 do ano subsequente ao seguinte.

| Processo | apresentado_em (hub.csv) | Dia em Brasília | Prazo correto | Prazo no hub | Situação |
|---|---|---|---|---|---|
| 0012345 (hub.csv:2) | 2025-04-02 | 02/04/2025 | 31/12/2026 | 31/12/2027 | **errado, +365 dias** (2/abr tratado como "depois") |
| 0023456 (hub.csv:3) | 2025-04-03 | 03/04/2025 | 31/12/2027 | 31/12/2027 | ok |
| 0034567 (hub.csv:4) | 2024-02-29 | 29/02/2024 | 31/12/2025 | 31/12/2025 | ok (29/02 não quebra a regra, mas quebraria um `replace(year=...)` ingênuo) |
| 0045678 (hub.csv:5) | 2025-04-02T23:30:00-03:00 | 02/04/2025 | 31/12/2026 | 31/12/2026 | ok (em UTC já seria 03/04) |
| 0056789 (hub.csv:6) | 2025-04-03T01:00:00Z | **02/04/2025** 22h | 31/12/2026 | 31/12/2027 | **errado, +365 dias** (usou a data UTC) |
| 0067890 | 2023-12-31 (só em apresentacoes.json) | 31/12/2023 | 31/12/2025 | não existe no hub | **vencido** e invisível |

Hoje é 26/11/2026: os dois prazos errados vencem em **35 dias**, e o hub mostra 1 ano e 35 dias. Detalhe: nenhuma regra única explica os três casos de 2/abr do hub (0012345 parece "< 2/abr", 0045678 parece "<= 2/abr" na data local, 0056789 parece data UTC). Hipótese: o cálculo foi feito por caminhos diferentes ou à mão. Vai para dúvidas.

### 2.3 Cruzamento tribunal.csv x hub.csv

| Processo | tribunal.csv | hub.csv | Divergência real? |
|---|---|---|---|
| 0012345 | linha 2, "Município de São Paulo", 45.000,00 | linha 2, "MUNICIPIO DE SAO PAULO", 45000.00 | não (só grafia; normalizado é igual) |
| 0023456 | linha 3, mascarado, 30.000,00 | linha 3, **sem máscara** `00234562120208260053`, **31000.00** | **sim: valor de face R$ 1.000,00 a mais no hub**; a máscara é falsa divergência |
| 0034567 | linha 4 | linha 4 | não |
| 0045678 | linha 5, **"União"** | linha 5, **"Município de Santos"** | **sim: ente devedor diferente** |
| 0056789 | ausente | linha 6, Estado de São Paulo, 22000.00 | **sim: só no hub** |
| 0067890 | linha 6, Município de São Paulo, 7.000,00 | ausente | **sim: só no tribunal** (tem apresentação e pagamento) |

Na comparação "texto exato" do passo 3, o operador vê 4 divergências de processo/ente onde só existe 1 real de ente (0045678), e pode deixar passar a divergência de valor no meio do ruído.

### 2.4 Destino de cada evento de pagamento

Linhas = linha da `{` do objeto em `pagamentos.json`.

| # | Linha | evento_id | Processo | Valor | Problema | Destino proposto |
|---|---|---|---|---|---|---|
| 1 | 2 | ev-001 | 0012345 | 15000.0 | versão antiga (atualizado 10/03) | descartado: substituído pela versão de 11/03 |
| 2 | 10 | ev-002 | 0012345 | "2.500,50" | valor texto BR, data `10/04/2025` | corrigido: 2500.50 e 2025-04-10 (o `atualizado_em` 2025-04-10 confirma dia/mês) |
| 3 | 18 | ev-003 | 0023456 | 8000 | nenhum | aceito |
| 4 | 26 | ev-002 | 0012345 | "2.500,50" | cópia idêntica da linha 10 | descartado: duplicata |
| 5 | 34 | ev-004 | 0023456 | null | valor ausente | dúvida (não dá para inventar valor) |
| 6 | 42 | ev-005 | `00234562120208260053` | 1200.0 | processo sem máscara | corrigido: máscara aplicada |
| 7 | 50 | ev-006 | 0034567 | 5000 | nenhum | aceito |
| 8 | 58 | ev-007 | 0034567 | 5000 | tipo "estorno" (doc diz "sempre pagamento") | aceito como estorno, **subtrai** (confirmar) |
| 9 | 66 | ev-001 | 0012345 | 15500.0 | versão nova, mas **pago em 10/03/2025, antes da apresentação em 02/04/2025** | dúvida (decisão sua, ver seção 4) |
| 10 | 74 | ev-008 | 0045678 | 3000 | ente divergente no precatório | aceito (o pagamento em si está ok) |
| 11 | 82 | ev-009 | 0056789 | -200 | pagamento negativo; processo não existe no tribunal | dúvida |
| 12 | 90 | ev-010 | "" | 750 | processo vazio | dúvida (não dá para atribuir) |
| 13 | 98 | ev-011 | 0067890 | 4000 | processo não existe no hub | aceito (existe no tribunal e em apresentações), com alerta |

Outras evidências: o arquivo vai de 20/02/2025 a 10/08/2025 (`atualizado_em`), ou seja ~6 meses, não 7 dias como o fluxo diz. E se a data `10/04/2025` fosse lida no padrão americano (o `DateStyle` padrão do PostgreSQL é `ISO, MDY`) viraria 04/10/2025, em silêncio.

## 3. Total pago: sistema atual x correto

### Hipóteses sobre o sistema atual (não tenho o código, então deixo explícito)

- H1: o evento é ligado ao precatório pelo número **exatamente como escrito** (mesmo critério do passo 3; o schema exige FK).
- H2: valor tem que ser número JSON; texto ou null falha e é ignorado (passo 5).
- H3: o script soma o valor sem olhar o `tipo` ("soma cada valor", passo 2).
- H4: valor negativo é barrado pelo `CHECK (valor > 0)` e ignorado.
- H5: não há deduplicação (não existe UNIQUE em `evento_id`).
- Uma única execução, com este arquivo.

### Resultado

| Processo | Valor face | Sistema atual | Como chega nisso | Correto (aceitos) | Em dúvida (fora do total) | Erro do sistema |
|---|---|---|---|---|---|---|
| 0012345 | 45.000,00 | **30.500,00** | ev-001 v1 15.000 + ev-001 v2 15.500; ev-002 (texto) perdido 2x | **18.000,50** (15.500 + 2.500,50) | (ev-001 se você decidir pela dúvida) | **+12.499,50** |
| 0023456 | 30.000,00 / 31.000,00 | **1.200,00** | hub tem o número sem máscara: só ev-005 casa; ev-003 (mascarado) e ev-004 (null) perdidos | **9.200,00** (8.000 + 1.200) | ev-004 (valor desconhecido) | **-8.000,00** |
| 0034567 | 12.500,00 | **10.000,00** | pagamento 5.000 + estorno 5.000 somados | **0,00** | | **+10.000,00** |
| 0045678 | 9.800,00 | 3.000,00 | ok | 3.000,00 | | 0,00 |
| 0056789 | 22.000,00 (só hub) | 0,00 | -200 barrado pelo CHECK | 0,00 | -200,00 (ev-009) | 0,00 |
| 0067890 | 7.000,00 (só tribunal) | **0,00** | não existe no hub, FK falha, ignorado | **4.000,00** | | **-4.000,00** |
| (vazio) | | 0,00 | ignorado | | 750,00 (ev-010) | |
| **Total** | | **44.700,00** | | **34.200,50** | 3 eventos | líquido **+10.499,50**, bruto **34.499,50** |

O erro líquido (R$ 10,5 mil) esconde R$ 34,5 mil de erro bruto, porque há erro para cima e para baixo que se compensam. Isso explica bem "os números não batem, mas ninguém sabe onde".

Se ev-001 for para dúvida, o correto de 0012345 cai para 2.500,50 e o total aceito para 18.700,50.

Destaque: 0034567 aparece 80% quitado no sistema (10.000 de 12.500), mas recebeu **zero**, e o prazo dele **venceu em 31/12/2025**.

### Efeito da janela de 7 dias e do reprocessamento

- Cada arquivo diário traz os últimos 7 dias e o script soma tudo. Um evento aparece em até 7 arquivos seguidos, então em regime normal **cada pagamento é somado 7 vezes**. Exemplo: ev-008 (3.000) vira 21.000 em uma semana, mais que o dobro do valor de face de 0045678 (9.800). Aplicado ao arquivo todo, os 44.700 viram ~312.900, mais que a soma dos valores de face do hub inteiro (120.300).
- Correção de evento (ev-001 15.000 -> 15.500) também soma as duas versões, porque cada uma vem num arquivo diferente.
- Se a importação falha no evento k e o operador roda de novo, os eventos 1 a k-1 daquele arquivo são somados mais uma vez (sem transação, sem controle de arquivo importado).
- A cópia idêntica de ev-002 dentro do mesmo arquivo (linhas 10 e 26) mostra que o tribunal também reenvia eventos; não dá para confiar no arquivo para não repetir.

## 4. Tabela de problemas (do mais grave para o menos grave)

| Id | Título | Evidência | Impacto | Causa / consequência | Gravidade |
|---|---|---|---|---|---|
| P01 | Importação soma e não é idempotente | ENUNCIADO.md passos 1 e 2; `schema.sql:11` sem UNIQUE em `evento_id`; ev-001 (L2 e L66) e ev-002 (L10 e L26) repetidos | cada pagamento contado até 7x por semana, mais 1x a cada reprocessamento; já no arquivo único: +15.000 em 0012345 | **causa raiz** (processo + script + banco) | crítica |
| P02 | Prazo de pagamento errado no hub | hub.csv:2 (02/04 tratado como depois) e hub.csv:6 (data UTC em vez de Brasília) | 2 precatórios vencem em 35 dias e o hub diz 2027; carteira priorizada errado | causa: regra de borda e fuso mal implementadas; formato misto de data (P11) contribui | crítica |
| P03 | Estorno somado como pagamento | pagamentos.json L58 (ev-007); DOCUMENTACAO_TRIBUNAL.md:15 "Sempre pagamento"; `schema.sql:12-13` aceita estorno com valor positivo | 0034567: sistema 10.000, correto 0; parece 80% pago e está vencido desde 31/12/2025 | consequência de doc desatualizada (P13) + script ignorando `tipo` | crítica |
| P04 | Eventos rejeitados somem em silêncio | ENUNCIADO.md passo 5; afeta ev-002, ev-003, ev-004, ev-009, ev-010, ev-011 | R$ 14.500,50 de pagamentos reais não contados (2.500,50 + 8.000 + 4.000), mais 3 eventos que ninguém revisa | causa de "ninguém sabe onde não bate"; amplifica P05, P07, P09 | alta |
| P05 | Precatório só no tribunal (0067890) e só no hub (0056789) | tribunal.csv:6 sem par no hub; hub.csv:6 sem par no tribunal | 0067890: R$ 7.000 de face fora da carteira, pagamento de 4.000 perdido, prazo já vencido; 0056789: R$ 22.000 na carteira sem respaldo do tribunal | causa desconhecida (dúvida); consequência provável da conciliação manual por texto (P07) | alta |
| P06 | Ente devedor diferente em 0045678 | tribunal.csv:5 "União" x hub.csv:5 "Município de Santos" | cobrança/prioridade no ente errado; União e município têm regimes e filas diferentes | dúvida: qual está certo | alta |
| P07 | Número CNJ com e sem máscara + comparação por texto exato | hub.csv:3 e pagamentos.json L42 sem máscara; ENUNCIADO.md passo 3; `schema.sql:3` `CHAR(20)` | ev-003 (8.000) não casa com o hub; falsas divergências na conferência | causa de parte de P04 e do ruído na conciliação | alta |
| P08 | Valor de face diferente em 0023456 | tribunal.csv:3 30.000,00 x hub.csv:3 31000.00 | R$ 1.000,00 a mais na carteira (3,3%) | dúvida: qual está certo | média |
| P09 | Valores e datas fora do leiaute em pagamentos.json | L10/L26 `"2.500,50"` e `"10/04/2025"`; L34 `null`; L82 `-200`; L90 processo `""` | valor texto rejeitado (2.500,50 perdido); data DD/MM pode virar MM/DD em silêncio; null, negativo e vazio sem destino | consequência de doc não seguida pelo tribunal; vira P04 | média |
| P10 | tribunal.csv fora do leiaute | bytes: `0xED`/`0xE3`, `;`, `45.000,00`, CRLF | quem lê conforme a doc (UTF-8, vírgula, ponto decimal) quebra ou lê errado | **consequência provável do passo 3** (Excel pt-BR re-salva); hipótese, porque não vi o anexo original; causa de dificuldade na conciliação | média |
| P11 | Data de apresentação em formatos misturados | hub.csv:2-6 e apresentacoes.json: data pura, `-03:00` e `Z` | sem regra de fuso, gera P02 | causa de P02 | média |
| P12 | Pagamento antes da apresentação | ev-001 pago 10/03/2025, apresentado 02/04/2025 | 15.500 que talvez não pertença a esse precatório (ou data errada) | dúvida | média |
| P13 | Documentação incompleta/desatualizada | DOCUMENTACAO_TRIBUNAL.md: "sempre pagamento" (falso), sem fuso, sem regra de reenvio/correção de evento, `apresentacoes.json` não documentado, arquivo "7 dias" cobre ~6 meses | integração feita sobre premissas falsas | causa de P03 e P09 | média |
| P14 | Schema não acompanha os dados | `CHAR(20)` (masked tem 25); sem UNIQUE `evento_id`; sem `atualizado_em`; sem `apresentado_em`/`prazo_pagamento` (mas o hub.csv exporta esses campos); sem tabela de rejeitados nem de arquivos importados | impede dedup por versão, idempotência e auditoria | causa de P01 e P04; o `CHECK valor > 0` em si é coerente com "valor positivo + sinal pelo tipo", o problema é o script não usar o tipo | média |
| P15 | DV do CNJ inválido em todos os números | seção 2.1 | em dados reais indicaria erro de digitação; aqui provavelmente é dado fictício | isolado | baixa (no case) |
| P16 | Grafia do ente diferente | hub.csv:2 "MUNICIPIO DE SAO PAULO" x tribunal.csv:2 "Município de São Paulo" | só falsa divergência na conferência manual | consequência de comparar texto exato | baixa |

Observação sobre o schema: o hub.csv tem 4 números com máscara (25 caracteres), que não cabem em `CHAR(20)` (o PostgreSQL dá erro). Ou o `schema.sql` não é o que está em produção, ou a exportação reformata. Vai para dúvidas.

## 5. Decisões que preciso de você antes da Etapa 2

1. **ev-001 pago antes da apresentação**: dúvida (fora do total, total 0012345 = 2.500,50) ou aceito com alerta (18.000,50)? Eu sugiro dúvida, mas é discutível: pode ser só a data de apresentação errada.
2. **DV inválido**: alerta não bloqueante (sugestão, senão a base fica vazia) ou bloqueante?
3. **Divergência tribunal x hub (valor de face, ente)**: usar o tribunal como fonte da verdade e marcar "divergente" (sugestão), ou mandar o precatório inteiro para dúvida?
4. **0067890 (só no tribunal)**: entra na base com alerta "ausente no hub" (sugestão)? E **0056789 (só no hub)**: entra com alerta "ausente no tribunal" ou vai para dúvida?
5. **Estorno**: valor positivo com `tipo = estorno` subtrai (sugestão). E um estorno com valor negativo, se aparecer, eu trataria como dúvida.
6. **Pagamento negativo (ev-009)**: dúvida (sugestão), não converter sozinho em estorno.
7. **`saida/` no Git**: sugiro versionar, para o avaliador ver o resultado sem rodar.
8. Seu home (`C:\Users\Jeleia`) já é um repositório Git. O `git init` dentro de `case-precatorios` cria um repositório próprio, separado; só aviso para não confundir.
