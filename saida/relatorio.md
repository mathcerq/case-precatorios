# Relatório da limpeza

Gerado por `python -m limpeza`. Os arquivos originais não foram alterados.

## Arquivos lidos

| Arquivo | Registros | Codificação | Separador | Observações |
|---|---|---|---|---|
| tribunal.csv | 5 | cp1252 | ponto e vírgula | não está em UTF-8; lido como cp1252 |
| hub.csv | 5 | utf-8-sig | vírgula |  |
| apresentacoes.json | 6 | utf-8-sig | (JSON) |  |
| pagamentos.json | 13 | utf-8-sig | (JSON) |  |

## Resumo

- Precatórios na base: **5** (1 ausente no hub, 2 conciliado, 2 divergente); em dúvida: **1**
- Pagamentos válidos: **7**; eventos em dúvida: **4** (somam R$ 16.050,00, mais 1 sem valor)
- Total pago na base: **R$ 18.700,50**
- Divergências tribunal x hub: **4**

| Arquivo | aceito | corrigido | descartado | duvida | Total |
|---|---|---|---|---|---|
| tribunal.csv | 0 | 5 | 0 | 0 | 5 |
| hub.csv | 1 | 3 | 0 | 1 | 5 |
| apresentacoes.json | 5 | 0 | 0 | 1 | 6 |
| pagamentos.json | 5 | 2 | 2 | 4 | 13 |

## Total pago por precatório

| Processo | Ente devedor | Valor de face | Total pago | % pago | Em dúvida | Prazo | Situação | Alertas |
|---|---|---|---|---|---|---|---|---|
| 0012345-10.2019.8.26.0053 | Município de São Paulo | R$ 45.000,00 | R$ 2.500,50 | 5,56% | ev-001 (R$ 15.500,00) | 31/12/2026 | conciliado |  |
| 0023456-21.2020.8.26.0053 | Município de São Paulo | R$ 30.000,00 | R$ 9.200,00 | 30,67% | ev-004 (sem valor) | 31/12/2027 | divergente |  |
| 0034567-32.2018.8.26.0405 | Estado de São Paulo | R$ 12.500,00 | R$ 0,00 | 0,00% |  | 31/12/2025 | conciliado |  |
| 0045678-43.2021.5.02.0011 | União | R$ 9.800,00 | R$ 3.000,00 | 30,61% |  | 31/12/2026 | divergente |  |
| 0067890-65.2016.8.26.0053 | Município de São Paulo | R$ 7.000,00 | R$ 4.000,00 | 57,14% |  | 31/12/2025 | ausente no hub |  |
| 0056789-54.2017.4.03.6100 | | | fora da base | | | | dúvida | consta só no hub.csv; o tribunal.csv (fonte da verdade) não lista este processo |

## Divergências tribunal x hub

| Processo | Campo | Correto | No hub | Decisão |
|---|---|---|---|---|
| 0012345-10.2019.8.26.0053 | prazo_pagamento | 2026-12-31 | 2027-12-31 | vale o recalculado |
| 0023456-21.2020.8.26.0053 | valor_face | 30000.00 | 31000.00 | vale o tribunal |
| 0045678-43.2021.5.02.0011 | ente_devedor | União | Município de Santos | vale o tribunal |
| 0056789-54.2017.4.03.6100 | prazo_pagamento | 2026-12-31 | 2027-12-31 | precatório em dúvida; se for confirmado, vale o recalculado |

## Dúvidas (revisão humana, fora da base e do total) (6)

| Onde | Chave | Motivo |
|---|---|---|
| hub.csv:6 | 0056789-54.2017.4.03.6100 | consta só no hub.csv; o tribunal.csv (fonte da verdade) não lista este processo; dígito verificador do CNJ inválido (esperado 37); prazo_pagamento 2027-12-31 no hub; o correto seria 2026-12-31 |
| apresentacoes.json:18 | 0056789-54.2017.4.03.6100 | precatório em dúvida (só no hub.csv); apresentado_em: data e hora convertida para o horário de Brasília (em 2025-04-03T01:00:00Z o dia muda para 2025-04-02) |
| pagamentos.json:34 | ev-004 | valor ausente (null); precatório divergente (ver conciliação) |
| pagamentos.json:66 | ev-001 | pago em 2025-03-10, antes da apresentação do precatório em 2025-04-02 |
| pagamentos.json:82 | ev-009 | precatório em dúvida (consta só no hub.csv; o tribunal.csv (fonte da verdade) não lista este processo); valor -200 não positivo para o tipo 'pagamento': pode ser estorno com tipo errado ou erro de sinal |
| pagamentos.json:90 | ev-010 | número do processo vazio: não dá para saber de qual precatório é o pagamento |

## Correções (10)

| Onde | Chave | Motivo |
|---|---|---|
| tribunal.csv:2 | 0012345-10.2019.8.26.0053 | valor_face em formato BR (45.000,00) convertido para 45000.00; dígito verificador do CNJ inválido (esperado 72) |
| tribunal.csv:3 | 0023456-21.2020.8.26.0053 | valor_face em formato BR (30.000,00) convertido para 30000.00; dígito verificador do CNJ inválido (esperado 19) |
| tribunal.csv:4 | 0034567-32.2018.8.26.0405 | valor_face em formato BR (12.500,00) convertido para 12500.00; dígito verificador do CNJ inválido (esperado 79) |
| tribunal.csv:5 | 0045678-43.2021.5.02.0011 | valor_face em formato BR (9.800,00) convertido para 9800.00; dígito verificador do CNJ inválido (esperado 91) |
| tribunal.csv:6 | 0067890-65.2016.8.26.0053 | valor_face em formato BR (7.000,00) convertido para 7000.00; dígito verificador do CNJ inválido (esperado 35) |
| hub.csv:2 | 0012345-10.2019.8.26.0053 | prazo_pagamento 2027-12-31 substituído por 2026-12-31 (vale o recalculado); mesmo ente com grafia diferente ('MUNICIPIO DE SAO PAULO' x 'Município de São Paulo'); conciliado com tribunal.csv:2 |
| hub.csv:3 | 0023456-21.2020.8.26.0053 | número sem máscara (00234562120208260053) formatado como 0023456-21.2020.8.26.0053; valor_face '31000.00' substituído por '30000.00' do tribunal; conciliado com tribunal.csv:3 |
| hub.csv:5 | 0045678-43.2021.5.02.0011 | ente_devedor 'Município de Santos' substituído por 'União' do tribunal; apresentado_em: data e hora convertida para o horário de Brasília; conciliado com tribunal.csv:5 |
| pagamentos.json:10 | ev-002 | valor em texto ('2.500,50') convertido para 2500.50; data_pagamento '10/04/2025': data em DD/MM/AAAA convertida (2025-04-10) |
| pagamentos.json:42 | ev-005 | processo sem máscara (00234562120208260053) formatado como 0023456-21.2020.8.26.0053; precatório divergente (ver conciliação) |

## Descartes (2)

| Onde | Chave | Motivo |
|---|---|---|
| pagamentos.json:2 | ev-001 | substituída pela versão de pagamentos.json:66 (atualizado_em 2025-03-11T09:00:00-03:00; mudou valor: 15000.0 -> 15500.0) |
| pagamentos.json:26 | ev-002 | cópia idêntica de pagamentos.json:10 |

## Aceitos com observação (6)

| Onde | Chave | Observação |
|---|---|---|
| hub.csv:4 | 0034567-32.2018.8.26.0405 | conciliado com tribunal.csv:4 |
| apresentacoes.json:14 | 0045678-43.2021.5.02.0011 | apresentado_em: data e hora convertida para o horário de Brasília |
| pagamentos.json:18 | ev-003 | precatório divergente (ver conciliação) |
| pagamentos.json:58 | ev-007 | estorno: subtrai do total pago (a documentação diz que o tipo é sempre 'pagamento') |
| pagamentos.json:74 | ev-008 | precatório divergente (ver conciliação) |
| pagamentos.json:98 | ev-011 | precatório ausente no hub (ver conciliação) |
