# Diagnóstico: por que os números não batem com os do tribunal

## Resumo executivo

1. O total pago está errado porque o script **soma** cada evento ao total: o mesmo pagamento entra várias vezes (o arquivo diário repete os últimos 7 dias e o operador reprocessa após falha), o **estorno é somado** como pagamento e o que o script não consegue ler é **ignorado sem aviso**.
2. Com os dados do case, o sistema mostraria **R$ 44.700,00** pagos; o valor confiável é **R$ 18.700,50** (R$ 34.200,50 se o pagamento em dúvida de R$ 15.500 for confirmado). Há erro para cima e para baixo: **R$ 34.499,50 de erro bruto** escondidos em um líquido de R$ 10.499,50.
3. Dois precatórios estão com prazo **um ano depois** do correto no hub (0012345 e 0056789): vencem em 31/12/2026, **daqui a 35 dias**. Um precatório do tribunal (0067890, R$ 7.000) **não existe no hub** e já venceu em 31/12/2025.
4. Existem divergências reais entre tribunal e hub (ente devedor de 0045678, valor de face de 0023456, um processo só no hub), escondidas no meio de falsas divergências de grafia e máscara que a conferência manual não separa.
5. Proposta: importação idempotente por `evento_id`, total sempre calculado (nunca acumulado), quarentena com alerta para o que não entra, conciliação automática por chave normalizada e parar de abrir o CSV no Excel.

Datas relativas a hoje (26/11/2026).

---

## Como cheguei nisso

- Li os arquivos byte a byte (codificação, separador, BOM, quebra de linha), cruzei os quatro entre si e contra a documentação, o schema e as regras do enunciado. Scripts em `analise/inspecao/`, rascunho em `analise/etapa1.md`.
- Recalculei prazo e dígito verificador (DV) de todos os processos. O algoritmo do DV foi conferido com um número real do CNJ (`0003741-14.2019.2.00.0000`).
- Simulei o "sistema atual" a partir da descrição do fluxo. **Não tenho o código dele**, então as hipóteses estão explícitas abaixo e viraram perguntas para a operação.
- O programa de limpeza (`python -m limpeza`) reproduz esses números e os testes (`pytest`) travam as regras. A saída está em `saida/relatorio.md`.

## Total pago: sistema atual x correto

Hipóteses sobre o sistema atual: (H1) liga o evento ao precatório pelo número **exatamente como escrito**; (H2) valor tem que ser número JSON, texto e nulo falham e são ignorados (passo 5); (H3) soma sem olhar o `tipo` ("soma cada valor", passo 2); (H4) negativo é barrado pelo `CHECK (valor > 0)` e ignorado; (H5) sem deduplicação (não há UNIQUE em `evento_id`). Uma execução, com este arquivo.

| Processo | Valor de face | Sistema atual | Como chega nisso | Base limpa | Em dúvida | Erro do sistema* |
|---|---|---|---|---|---|---|
| 0012345 | 45.000,00 | **30.500,00** | ev-001 antigo (15.000) + ev-001 novo (15.500); ev-002 em texto perdido 2x | **2.500,50** | ev-001: 15.500,00 | **+12.499,50** |
| 0023456 | 30.000,00 | **1.200,00** | hub guarda o número sem máscara: só ev-005 casa; ev-003 (mascarado) e ev-004 (nulo) perdidos | **9.200,00** | ev-004: sem valor | **-8.000,00** |
| 0034567 | 12.500,00 | **10.000,00** | pagamento 5.000 + estorno 5.000 somados | **0,00** | | **+10.000,00** |
| 0045678 | 9.800,00 | 3.000,00 | ok | 3.000,00 | | 0,00 |
| 0067890 | 7.000,00 | **0,00** | não existe no hub; FK falha; ignorado | **4.000,00** | | **-4.000,00** |
| 0056789 | (só hub) 22.000,00 | 0,00 | -200 barrado pelo CHECK | fora da base | ev-009: -200,00 | |
| (vazio) | | 0,00 | ignorado | | ev-010: 750,00 | |
| **Total** | | **44.700,00** | | **18.700,50** | | líquido **+10.499,50**, bruto **34.499,50** |

\* Comparado com o valor correto **se ev-001 for confirmado** (0012345 = 18.000,50; total 34.200,50), para medir só o erro do sistema e não a minha decisão de colocar ev-001 em dúvida.

Destaque: **0034567 aparece 80% quitado** no sistema (10.000 de 12.500), mas recebeu **zero**, e o prazo dele venceu em 31/12/2025.

**Isso é com uma única execução.** No fluxo real, cada evento aparece em até 7 arquivos diários seguidos e é somado a cada um. Exemplo: ev-008 (3.000) chegaria a 21.000 em uma semana, mais que o dobro do valor de face de 0045678 (9.800). Aplicado ao arquivo todo, os 44.700 virariam cerca de 312.900, mais que a soma dos valores de face do hub inteiro (120.300). Cada reprocessamento após falha soma de novo os eventos que já tinham entrado.

---

## Diagnóstico (do mais grave para o menos grave)

Gravidade: crítica = número errado que já afeta decisão (dinheiro ou prazo); alta = perda ou erro de dado que ninguém vê; média = fonte de erro que gera os outros; baixa = ruído.

| Id | Problema | Gravidade | Causa ou consequência |
|---|---|---|---|
| P01 | Importação soma e não é idempotente | crítica | **causa raiz** |
| P02 | Prazo de pagamento errado no hub | crítica | consequência de P11 + regra mal implementada |
| P03 | Estorno somado como pagamento | crítica | consequência de P13 |
| P04 | Eventos rejeitados somem sem aviso | alta | **causa** de ninguém saber onde está o erro |
| P05 | Processo só no tribunal (0067890) e só no hub (0056789) | alta | provável consequência de P07 (dúvida) |
| P06 | Ente devedor diferente em 0045678 | alta | dúvida |
| P07 | CNJ com e sem máscara + comparação por texto exato | alta | causa de parte de P04 e P05 |
| P08 | Valor de face diferente em 0023456 | média | dúvida |
| P09 | Valor e data fora do leiaute em `pagamentos.json` | média | consequência de P13; vira P04 |
| P10 | `tribunal.csv` fora do leiaute | média | consequência provável do passo 3 (Excel) |
| P11 | Data de apresentação em formatos misturados | média | causa de P02 |
| P12 | Pagamento antes da apresentação | média | dúvida |
| P13 | Documentação incompleta e desatualizada | média | causa de P03 e P09 |
| P14 | Schema não acompanha os dados | média | causa de P01 e P04 |
| P15 | DV do CNJ inválido em todos os números | baixa | isolado |
| P16 | Mesmo ente escrito de formas diferentes | baixa | consequência da comparação exata |

Como os problemas se ligam:

```
Excel no passo 3 ──> P10 tribunal.csv fora do leiaute ──┐
Comparação por texto exato ──> P07, P16 ────────────────┼──> conciliação manual falha ──> P05, P06, P08 passam despercebidos
P11 formatos de data misturados ──> P02 prazo errado    │
P13 documentação errada ──> P03 estorno somado, P09 ──> P04 ignorado em silêncio
P14 schema (sem UNIQUE, sem atualizado_em) + script que soma ──> P01 duplicidade
                                       todos ──> "os números não batem, mas ninguém sabe onde"
```

### P01. Importação soma e não é idempotente (crítica, causa raiz)

- **Evidência:** ENUNCIADO.md passos 1 e 2 (arquivo com 7 dias, script soma, operador roda de novo); `schema.sql:11` sem UNIQUE em `evento_id`; `pagamentos.json` L2 e L66 (ev-001 em duas versões) e L10 e L26 (ev-002 idêntico duas vezes no mesmo arquivo).
- **Impacto:** cada pagamento é contado até 7 vezes por semana, mais uma por reprocessamento. No arquivo único já são +15.000 em 0012345 (versão antiga do ev-001 somada junto com a nova). O total cresce todo dia mesmo sem pagamento novo e pode passar do valor de face.
- **Relação:** causa raiz. Combina processo (somar janela), script (acumular em vez de recalcular) e banco (P14: nada impede duplicata).

### P02. Prazo de pagamento errado no hub (crítica)

- **Evidência:**

  | Linha | apresentado_em | Dia em Brasília | Correto | Hub |
  |---|---|---|---|---|
  | hub.csv:2 (0012345) | 2025-04-02 | 02/04/2025 | 31/12/2026 | **31/12/2027** |
  | hub.csv:3 (0023456) | 2025-04-03 | 03/04/2025 | 31/12/2027 | 31/12/2027 |
  | hub.csv:4 (0034567) | 2024-02-29 | 29/02/2024 | 31/12/2025 | 31/12/2025 |
  | hub.csv:5 (0045678) | 2025-04-02T23:30:00-03:00 | 02/04/2025 | 31/12/2026 | 31/12/2026 |
  | hub.csv:6 (0056789) | 2025-04-03T01:00:00Z | **02/04/2025** (22h) | 31/12/2026 | **31/12/2027** |
  | apresentacoes.json:22 (0067890) | 2023-12-31 | 31/12/2023 | 31/12/2025 | não existe no hub |

- **Impacto:** a equipe prioriza a carteira por esse prazo. Dois precatórios vencem em 35 dias e o hub diz 1 ano e 35 dias. 0067890 já venceu e não aparece.
- **Relação:** 0012345 tratou 2 de abril como "depois" (comparação `<` em vez de `<=`); 0056789 usou o dia em UTC, não em Brasília (P11). Nenhuma regra única explica os três casos de 2 de abril (0045678 está certo), então suspeito de cálculo por caminhos diferentes ou manual: vai para dúvidas.

### P03. Estorno somado como pagamento (crítica)

- **Evidência:** `pagamentos.json` L58 (ev-007, `"tipo": "estorno"`, 5.000); DOCUMENTACAO_TRIBUNAL.md:15 diz que o tipo é "Sempre pagamento"; `schema.sql:12-13` aceita estorno com valor positivo.
- **Impacto:** 0034567 aparece com 10.000 pagos quando recebeu 0. Em um precatório vencido, a equipe acha que está quase quitado.
- **Relação:** consequência de P13 (o script foi feito para a documentação) e do script ignorar o tipo. O `CHECK (valor > 0)` em si é coerente com "valor positivo e sinal pelo tipo"; o erro está em quem soma.

### P04. Eventos rejeitados somem sem aviso (alta)

- **Evidência:** ENUNCIADO.md passo 5. No arquivo: ev-002 (texto), ev-003 (máscara não casa), ev-004 (nulo), ev-009 (negativo), ev-010 (sem processo), ev-011 (processo fora do hub).
- **Impacto:** **R$ 14.500,50** de pagamentos reais não contados (ev-002 2.500,50 + ev-003 8.000 + ev-011 4.000), mais três eventos que ninguém revisa. É por isso que a operação sabe que não bate, mas não sabe onde.
- **Relação:** causa da invisibilidade; amplifica P05, P07 e P09.

### P05. Processo só de um lado (alta)

- **Evidência:** tribunal.csv:6 (0067890) sem par no hub; hub.csv:6 (0056789) sem par no tribunal.
- **Impacto:** 0067890: R$ 7.000 de face fora da carteira, pagamento de 4.000 perdido, prazo vencido. 0056789: R$ 22.000 na carteira sem respaldo do tribunal (é o único processo da Justiça Federal, J=4 TR=03, com "Estado de São Paulo" como devedor, o que é incomum; isso é hipótese).
- **Relação:** causa desconhecida (dúvida). A conciliação manual por texto exato (P07) torna fácil não perceber.

### P06. Ente devedor diferente em 0045678 (alta)

- **Evidência:** tribunal.csv:5 "União" x hub.csv:5 "Município de Santos".
- **Impacto:** devedor errado significa fila, regime de pagamento e cobrança errados.
- **Relação:** dúvida (não sei qual está certo). Na limpeza vale o tribunal e o precatório fica marcado como divergente.

### P07. Número CNJ com e sem máscara, comparação por texto exato (alta)

- **Evidência:** hub.csv:3 e pagamentos.json L42 sem máscara (`00234562120208260053`), o resto com máscara; ENUNCIADO.md passo 3 ("exatamente como estão escritos"); `schema.sql:3` `CHAR(20)`, onde o número com máscara (25 caracteres) nem cabe (testado: `value too long for type character(20)`).
- **Impacto:** ev-003 (8.000) não casa com o precatório do hub; a conferência mostra divergência onde não há.
- **Relação:** causa de parte de P04 e do ruído na conciliação.

### P08. Valor de face diferente em 0023456 (média)

- **Evidência:** tribunal.csv:3 `30.000,00` x hub.csv:3 `31000.00`.
- **Impacto:** R$ 1.000 a mais na carteira (3,3%).
- **Relação:** dúvida. Na limpeza vale o tribunal.

### P09. Valores e datas fora do leiaute em `pagamentos.json` (média)

- **Evidência:** L10 e L26 `"valor": "2.500,50"` e `"data_pagamento": "10/04/2025"`; L34 `null`; L82 `-200`; L90 `"processo": ""`.
- **Impacto:** valor em texto é rejeitado (2.500,50 perdido). A data `10/04/2025` lida no padrão americano (o `DateStyle` padrão do PostgreSQL é `ISO, MDY`) viraria 04/10/2025 em silêncio. O `atualizado_em` 2025-04-10 confirma que é 10 de abril: o programa usa essa checagem para pegar troca de dia e mês.
- **Relação:** consequência de P13 (o tribunal não segue o próprio leiaute); vira P04.

### P10. `tribunal.csv` fora do leiaute (média)

- **Evidência:** a documentação pede UTF-8 e vírgula. O arquivo tem bytes `0xED` ("í") e `0xE3` ("ã") em Latin-1/cp1252 (decodificar como UTF-8 falha na posição 72), separador `;`, valores `45.000,00` e CRLF.
- **Impacto:** quem lê conforme a documentação quebra ou lê errado (uma coluna só, acentos corrompidos, valor ilegível).
- **Relação:** **consequência provável do passo 3**: as três divergências batem com o "Salvar como CSV" do Excel em português no Windows. É hipótese porque não vi o anexo original do e-mail (está nas dúvidas). Causa de dificuldade na conciliação.

### P11. Data de apresentação em formatos misturados (média)

- **Evidência:** hub.csv:2-6 e apresentacoes.json misturam `2025-04-02`, `2025-04-02T23:30:00-03:00` e `2025-04-03T01:00:00Z`.
- **Impacto:** sem regra de fuso, o mesmo instante cai em dias diferentes, e no 2 de abril isso muda o prazo em um ano.
- **Relação:** causa de P02.

### P12. Pagamento antes da apresentação (média)

- **Evidência:** ev-001 (L66) pago em 10/03/2025; 0012345 apresentado em 02/04/2025 (apresentacoes.json:2).
- **Impacto:** R$ 15.500 que talvez não sejam desse precatório, ou uma das datas está errada.
- **Relação:** dúvida. Na limpeza o evento fica em revisão e fora do total.

### P13. Documentação incompleta e desatualizada (média)

- **Evidência:** DOCUMENTACAO_TRIBUNAL.md diz "Sempre pagamento" (falso, L58); não fala de fuso, de reenvio, de correção de evento (mesmo `evento_id` com outra versão) nem da janela de 7 dias; `apresentacoes.json` não está documentado; o arquivo "dos últimos 7 dias" cobre de 20/02 a 10/08/2025 (`atualizado_em`), uns 6 meses.
- **Impacto:** a integração foi construída sobre premissas falsas.
- **Relação:** causa de P03 e P09.

### P14. Schema não acompanha os dados (média)

- **Evidência:** `schema.sql`: `CHAR(20)` (linha 3); sem UNIQUE em `evento_id` (linha 11); sem `atualizado_em` em pagamento; sem `apresentado_em` e `prazo_pagamento`, embora o hub.csv exporte esses campos; nenhum lugar para evento rejeitado nem para controle de arquivo importado.
- **Impacto:** impede deduplicar por versão, reprocessar com segurança e auditar o que ficou de fora. Também sugere que o `schema.sql` não é o de produção (o hub tem números com máscara que não caberiam): dúvida.
- **Relação:** causa de P01 e P04.

### P15. DV do CNJ inválido em todos os números (baixa no case)

- **Evidência:** os 7 números falham no módulo 97 (ex.: 0012345-**10** deveria ser **72**). Os DVs seguem a sequência 10, 21, 32, 43, 54, 65.
- **Impacto:** em dados reais indicaria erro de digitação; aqui é coerente com o enunciado dizer que os processos são fictícios. Se a limpeza bloqueasse DV inválido, a base ficaria vazia. Decisão: alerta, com a opção `--dv-bloqueante` para produção.

### P16. Mesmo ente escrito de formas diferentes (baixa)

- **Evidência:** hub.csv:2 "MUNICIPIO DE SAO PAULO" x tribunal.csv:2 "Município de São Paulo".
- **Impacto:** só falsa divergência na conferência manual. A limpeza compara pela chave sem acento e caixa e mantém o nome do tribunal na saída.

---

## Prevenção

### No processo

1. **Parar de abrir e salvar o CSV no Excel.** Guardar o anexo original do e-mail como chegou (com hash) e só olhar cópias ou o relatório da limpeza. Isso elimina P10 na origem.
2. **Importação automática, idempotente e transacional.** Rodar de novo o mesmo arquivo, ou arquivos com janelas sobrepostas, tem que dar o mesmo resultado (é o que o programa e o upsert abaixo garantem). O operador deixa de ter medo de reprocessar.
3. **Nada ignorado em silêncio.** Todo evento que não entra vai para quarentena com o motivo e gera alerta para um responsável, com prazo para resolver. As dúvidas desta base (seção abaixo) viram a primeira fila.
4. **Conciliação automática tribunal x hub** a cada arquivo semanal, comparando por chave normalizada (20 dígitos do CNJ, ente sem acento e caixa), não por texto exato. A saída é a lista de divergências reais (`saida/divergencias.csv`), não uma conferência visual.
5. **Prazo calculado em um lugar só** (banco ou script, com teste), sempre com a data em Brasília. Recalcular agora todos os prazos da carteira: neste recorte, 2 de 5 estavam errados.
6. **Priorizar já:** 0067890 e 0034567 (vencidos em 31/12/2025, o segundo com estorno integral), 0012345 e 0056789 (vencem em 31/12/2026).
7. **Combinar com o tribunal uma versão nova do leiaute** (estorno, formatos, fuso, correção e reenvio de eventos, `apresentacoes.json`) e devolver para ele os registros que violam o leiaute, em vez de corrigir em silêncio para sempre.
8. **Fechamento periódico:** total pago no hub x extrato do tribunal por precatório.

### No script de importação

O programa de limpeza deste repositório já implementa as regras; para virar o importador:

- **Validar o leiaute na entrada** e registrar o desvio (codificação, separador, formato de valor e data) em vez de quebrar ou ignorar.
- **Chave canônica do processo:** 20 dígitos; máscara só na exibição; DV como alerta.
- **Nunca `total += valor`.** Gravar o evento por `evento_id` com upsert condicionado a `atualizado_em` e calcular o total por consulta.
- **Uma transação por arquivo**, registrada em `arquivo_importado` com hash e status. Se cair no meio, nada fica pela metade e rodar de novo é seguro.
- **Quarentena + alerta** para dúvida e descarte, com o registro original e o motivo.
- **Checagens de coerência:** pagamento antes da apresentação, data de pagamento depois do `atualizado_em` (pega troca de dia e mês), total maior que o valor de face, valor não positivo.
- **Testes automáticos** das regras arriscadas rodando a cada mudança (já existem em `tests/`).

### No banco

SQL completo e testado em `sql/001_migracao.sql` e `sql/002_upsert_pagamento.sql`. Rodei num PostgreSQL 16.4 (PGlite) a partir do `schema.sql` original, com dados no formato atual; o script do teste está em `sql/testar_migracao.mjs`. Os blocos e o porquê de cada um:

**1. Número do processo em 20 dígitos.** `CHAR(20)` não cabe a máscara e completa com espaços, o que atrapalha comparação. Guardo só os dígitos, valido o formato e calculo a versão com máscara.

```sql
ALTER TABLE precatorio
    ALTER COLUMN numero_processo TYPE VARCHAR(20)
    USING regexp_replace(numero_processo, '[^0-9]', '', 'g');
ALTER TABLE precatorio
    ADD CONSTRAINT precatorio_numero_20_digitos CHECK (numero_processo ~ '^[0-9]{20}$');
ALTER TABLE precatorio
    ADD COLUMN numero_formatado TEXT GENERATED ALWAYS AS (
        substr(numero_processo, 1, 7) || '-' || substr(numero_processo, 8, 2) || '.' ||
        substr(numero_processo, 10, 4) || '.' || substr(numero_processo, 14, 1) || '.' ||
        substr(numero_processo, 15, 2) || '.' || substr(numero_processo, 17, 4)
    ) STORED;
```

**2. Chave do ente para comparar sem acento e caixa**, preenchida pelo importador com a mesma regra do Python (o `unaccent` do PostgreSQL não pode ser usado em coluna gerada porque não é imutável). O nome original continua em `ente_devedor`.

```sql
ALTER TABLE precatorio ADD COLUMN ente_devedor_chave TEXT;
CREATE INDEX precatorio_ente_chave_idx ON precatorio (ente_devedor_chave);
ALTER TABLE precatorio ADD CONSTRAINT precatorio_valor_face_positivo CHECK (valor_face > 0);
```

**3. Apresentação e prazo.** O hub já exporta esses campos, mas o schema não tem. O importador grava o **dia em Brasília** e o texto original (auditoria); o prazo é uma coluna gerada, então ninguém digita e a regra do 2 de abril fica em um lugar só. Testado: 02/04/2025 dá 31/12/2026, 03/04/2025 dá 31/12/2027, 29/02/2024 dá 31/12/2025.

```sql
ALTER TABLE precatorio ADD COLUMN apresentado_em DATE;
ALTER TABLE precatorio ADD COLUMN apresentado_em_original TEXT;
ALTER TABLE precatorio ADD COLUMN prazo_pagamento DATE GENERATED ALWAYS AS (
    make_date(
        CAST(EXTRACT(YEAR FROM apresentado_em) AS INTEGER)
        + CASE
            WHEN EXTRACT(MONTH FROM apresentado_em) < 4
              OR (EXTRACT(MONTH FROM apresentado_em) = 4 AND EXTRACT(DAY FROM apresentado_em) <= 2)
            THEN 1   -- até 2 de abril, inclusive
            ELSE 2
          END,
        12, 31)
) STORED;
```

**4. Pagamento único por `evento_id`, com versão.** Sem `atualizado_em` não dá para saber qual versão vale; sem UNIQUE, nada impede a duplicata. As duplicatas atuais precisam sair antes do UNIQUE; como não há como saber a versão certa, fica a última inserida e o recomendado é reprocessar os arquivos com o importador novo.

```sql
ALTER TABLE pagamento ADD COLUMN atualizado_em TIMESTAMPTZ;
ALTER TABLE pagamento ADD COLUMN arquivo_id BIGINT REFERENCES arquivo_importado (id);
DELETE FROM pagamento AS antigo USING pagamento AS novo
WHERE antigo.evento_id = novo.evento_id AND antigo.id < novo.id;
ALTER TABLE pagamento ADD CONSTRAINT pagamento_evento_id_unico UNIQUE (evento_id);
```

**5. Upsert condicionado a `atualizado_em`** (`sql/002_upsert_pagamento.sql`). Versão mais nova atualiza; a mesma ou mais antiga não faz nada. Isso torna a janela de 7 dias e o reprocessamento inofensivos. Testado: versão antiga chegando depois não sobrescreve; o mesmo arquivo duas vezes não duplica.

```sql
INSERT INTO pagamento (precatorio_id, evento_id, tipo, valor, pago_em, atualizado_em, arquivo_id)
VALUES ($1, $2, $3, $4, $5, $6, $7)
ON CONFLICT (evento_id) DO UPDATE
SET precatorio_id = EXCLUDED.precatorio_id, tipo = EXCLUDED.tipo, valor = EXCLUDED.valor,
    pago_em = EXCLUDED.pago_em, atualizado_em = EXCLUDED.atualizado_em, arquivo_id = EXCLUDED.arquivo_id
WHERE pagamento.atualizado_em IS NULL OR pagamento.atualizado_em < EXCLUDED.atualizado_em;
```

**6. CHECK coerente com estorno.** Mantenho `CHECK (valor > 0)` e a convenção "valor sempre positivo, sinal pelo tipo", documentada no próprio banco. Um negativo como ev-009 continua barrado no banco, mas agora vai para a quarentena em vez de sumir.

```sql
COMMENT ON COLUMN pagamento.valor IS 'Sempre positivo. Estorno subtrai pelo tipo (ver total_pago_por_precatorio).';
```

**7. Total pago calculado, nunca acumulado.** Uma view resolve o estorno em um lugar só e o total não depende de quantas vezes algo rodou. Testado: 0034567 com pagamento e estorno de 5.000 dá 0,00.

```sql
CREATE VIEW total_pago_por_precatorio AS
SELECT pr.id, pr.numero_formatado, pr.valor_face,
       COALESCE(SUM(CASE pg.tipo WHEN 'estorno' THEN -pg.valor ELSE pg.valor END), 0) AS total_pago,
       COUNT(pg.id) AS eventos
FROM precatorio AS pr
LEFT JOIN pagamento AS pg ON pg.precatorio_id = pr.id
GROUP BY pr.id, pr.numero_formatado, pr.valor_face;
```

**8. Controle de arquivos importados.** O hash impede registrar o mesmo arquivo duas vezes e o status mostra importação que parou no meio; as contagens viram o alerta do dia.

```sql
CREATE TABLE arquivo_importado (
    id BIGSERIAL PRIMARY KEY,
    nome TEXT NOT NULL,
    tipo TEXT NOT NULL CHECK (tipo IN ('pagamentos', 'tribunal', 'hub', 'apresentacoes')),
    sha256 CHAR(64) NOT NULL UNIQUE,
    recebido_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    status TEXT NOT NULL DEFAULT 'processando' CHECK (status IN ('processando', 'concluido', 'falhou')),
    linhas_lidas INTEGER, aceitas INTEGER, corrigidas INTEGER, descartadas INTEGER, em_duvida INTEGER,
    erro TEXT
);
```

**9. Quarentena de eventos e divergências da conciliação.** É o "nada é ignorado em silêncio" no banco: o registro como veio, o motivo e quem resolveu.

```sql
CREATE TABLE evento_quarentena (
    id BIGSERIAL PRIMARY KEY,
    arquivo_id BIGINT NOT NULL REFERENCES arquivo_importado (id),
    linha INTEGER,
    evento_id TEXT,
    conteudo JSONB NOT NULL,
    destino TEXT NOT NULL CHECK (destino IN ('descartado', 'duvida')),
    motivos TEXT[] NOT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolvido_em TIMESTAMPTZ, resolvido_por TEXT, resolucao TEXT
);
CREATE INDEX evento_quarentena_pendentes_idx ON evento_quarentena (criado_em)
    WHERE destino = 'duvida' AND resolvido_em IS NULL;

CREATE TABLE divergencia_conciliacao (
    id BIGSERIAL PRIMARY KEY,
    arquivo_id BIGINT NOT NULL REFERENCES arquivo_importado (id),
    numero_processo VARCHAR(20) NOT NULL,
    campo TEXT NOT NULL,
    valor_tribunal TEXT, valor_hub TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolvido_em TIMESTAMPTZ, resolucao TEXT
);
```

O que fica fora do banco de propósito: "pagamento antes da apresentação" e "data de pagamento depois do `atualizado_em`" envolvem duas tabelas ou o arquivo de origem e ficam no importador, que manda para a quarentena.

---

## Dúvidas

### Para o tribunal

1. O `tribunal.csv` sai de vocês em UTF-8 com vírgula, como na documentação? Podem reenviar o anexo original? (Confirma se o Excel do passo 3 é a causa de P10.)
2. O tipo "estorno" existe oficialmente? O valor vem sempre positivo? O estorno aponta para o pagamento que está estornando?
3. Quando um evento é corrigido, ele volta com o mesmo `evento_id` e `atualizado_em` mais novo, substituindo o anterior (como ev-001)? Existe cancelamento de evento? Como é sinalizado?
4. ev-009 (L82): pagamento de **-200** em 0056789. É um estorno com o tipo errado ou erro de sinal?
5. ev-004 (L34): valor **nulo**. É um evento cancelado, pendente ou erro?
6. ev-010 (L90): R$ 750 **sem número de processo**. De qual precatório é?
7. ev-001 (L66): pago em **10/03/2025**, antes da apresentação de 0012345 em **02/04/2025**. Qual das datas está errada, ou o processo está errado?
8. 0045678: o devedor é a **União** ou o **Município de Santos**?
9. 0023456: o valor de face é **30.000** ou **31.000**? Houve atualização?
10. 0056789: por que não está na lista de precatórios? É de outro tribunal (é o único da Justiça Federal, J=4 TR=03)? Foi cancelado?
11. Os números enviados são os do sistema de vocês? Todos falham no dígito verificador.
12. O arquivo diário deveria ter 7 dias, mas este vai de 20/02 a 10/08/2025. O que define a janela? Em que fuso está `atualizado_em`, e `data_pagamento` é data local de Brasília?
13. `valor` pode vir como texto ("2.500,50") e `data_pagamento` como DD/MM/AAAA? A documentação diz número e AAAA-MM-DD.
14. `apresentacoes.json` não está documentado. Quem envia, com que frequência, e a data com horário está em que fuso?
15. A lista mistura processos da Justiça Estadual (8.26), do Trabalho (5.02) e Federal (4.03). Vem tudo de um só tribunal?

### Para a operação

1. Posso ver o código do script atual? Preciso confirmar as hipóteses H1 a H5 (como liga o evento ao precatório, o que faz com valor em texto, nulo e negativo, e com o tipo).
2. Qual é o total pago hoje no sistema por precatório? Serve para validar a simulação e medir o erro real acumulado.
3. O `schema.sql` é o de produção? O número com máscara não cabe em `CHAR(20)`, e o hub exporta `apresentado_em` e `prazo_pagamento`, que o schema não tem.
4. Como o prazo do hub é calculado hoje? Nenhuma regra única explica os três casos de 2 de abril. Alguém digita?
5. Por que 0067890 não está no hub? O cadastro é manual?
6. O hub é editado à mão (por exemplo, o valor de face de 31.000 de 0023456)?
7. Quantas vezes o script foi reexecutado após falha? Existe log das execuções?
8. Quem vai resolver a fila de dúvidas, em quanto tempo, e quem decide quando tribunal e hub divergem?
9. Quem mais usa o `hub.csv`? Mudar o número para 20 dígitos ou o formato de data afeta alguém?
10. Ao conferir no Excel, o operador também abre o `hub.csv`? O número sem máscara (`00234562120208260053`) perde os zeros à esquerda e vira notação científica no Excel. Isso é hipótese, mas explicaria números corrompidos.

---

## Limitações deste diagnóstico

- O "sistema atual" é uma simulação a partir da descrição do fluxo (hipóteses H1 a H5), não do código.
- Latin-1 e cp1252 dão o mesmo resultado para os bytes do `tribunal.csv`; o programa usa cp1252, que é o do Excel no Windows.
- A causa de P10 (Excel) é a explicação mais provável, mas só o anexo original confirma.
- O recorte tem 6 precatórios e 13 eventos; as proporções (2 de 5 prazos errados) servem de alerta, não de estatística.
