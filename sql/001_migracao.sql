-- Migração sobre o schema.sql atual (PostgreSQL 12 ou mais recente).
-- Roda em uma transação: se qualquer passo falhar, nada muda.
-- O porquê de cada bloco está em DIAGNOSTICO.md, seção "Prevenção no banco".

BEGIN;

-- 1. Controle de arquivos importados -------------------------------------------
-- Cada arquivo recebido vira uma linha. O sha256 impede registrar o mesmo
-- arquivo duas vezes e o status mostra importação que parou no meio.
CREATE TABLE arquivo_importado (
    id            BIGSERIAL PRIMARY KEY,
    nome          TEXT        NOT NULL,
    tipo          TEXT        NOT NULL CHECK (tipo IN ('pagamentos', 'tribunal', 'hub', 'apresentacoes')),
    sha256        CHAR(64)    NOT NULL UNIQUE,
    recebido_em   TIMESTAMPTZ NOT NULL DEFAULT now(),
    status        TEXT        NOT NULL DEFAULT 'processando'
                  CHECK (status IN ('processando', 'concluido', 'falhou')),
    linhas_lidas  INTEGER,
    aceitas       INTEGER,
    corrigidas    INTEGER,
    descartadas   INTEGER,
    em_duvida     INTEGER,
    erro          TEXT
);

-- 2. Número do processo ---------------------------------------------------------
-- CHAR(20) não cabe o número com máscara (25 caracteres) e completa com
-- espaços. Passa a guardar só os 20 dígitos; a máscara é calculada.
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

-- 3. Ente devedor: chave de comparação -------------------------------------------
-- Preenchida pelo script de importação (sem acento, maiúsculas, espaços simples),
-- a mesma regra de limpeza/normalizacao.py. O nome original continua em ente_devedor.
ALTER TABLE precatorio ADD COLUMN ente_devedor_chave TEXT;
CREATE INDEX precatorio_ente_chave_idx ON precatorio (ente_devedor_chave);

ALTER TABLE precatorio ADD CONSTRAINT precatorio_valor_face_positivo CHECK (valor_face > 0);

-- 4. Apresentação e prazo ----------------------------------------------------------
-- apresentado_em é o DIA já em horário de Brasília (o script converte).
-- O texto original fica guardado para auditoria. O prazo é calculado pelo
-- banco a partir da data: ninguém digita, e a regra fica em um lugar só.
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

-- 5. Pagamento: versão do evento e origem -----------------------------------------
ALTER TABLE pagamento ADD COLUMN atualizado_em TIMESTAMPTZ;
ALTER TABLE pagamento ADD COLUMN arquivo_id BIGINT REFERENCES arquivo_importado (id);

-- Os dados atuais têm duplicatas (o script somava a janela de 7 dias todo dia).
-- Sem atualizado_em não dá para saber qual versão é a certa, então fica a
-- última inserida; o recomendado é reprocessar os arquivos com o script novo.
DELETE FROM pagamento AS antigo
USING pagamento AS novo
WHERE antigo.evento_id = novo.evento_id
  AND antigo.id < novo.id;

ALTER TABLE pagamento ADD CONSTRAINT pagamento_evento_id_unico UNIQUE (evento_id);

-- O CHECK (valor > 0) continua: valor é sempre positivo e o sinal vem do tipo.
-- O problema não era o CHECK, era o script somar estorno como pagamento.
COMMENT ON COLUMN pagamento.valor IS 'Sempre positivo. Estorno subtrai pelo tipo (ver total_pago_por_precatorio).';

-- 6. Quarentena: nada é ignorado em silêncio ----------------------------------------
-- Todo evento que não entrou fica aqui com o motivo, até alguém resolver.
CREATE TABLE evento_quarentena (
    id             BIGSERIAL PRIMARY KEY,
    arquivo_id     BIGINT      NOT NULL REFERENCES arquivo_importado (id),
    linha          INTEGER,
    evento_id      TEXT,
    conteudo       JSONB       NOT NULL,   -- o registro como veio
    destino        TEXT        NOT NULL CHECK (destino IN ('descartado', 'duvida')),
    motivos        TEXT[]      NOT NULL,
    criado_em      TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolvido_em   TIMESTAMPTZ,
    resolvido_por  TEXT,
    resolucao      TEXT
);
CREATE INDEX evento_quarentena_pendentes_idx ON evento_quarentena (criado_em)
    WHERE destino = 'duvida' AND resolvido_em IS NULL;

-- 7. Divergências da conciliação tribunal x hub ---------------------------------------
CREATE TABLE divergencia_conciliacao (
    id               BIGSERIAL PRIMARY KEY,
    arquivo_id       BIGINT      NOT NULL REFERENCES arquivo_importado (id),
    numero_processo  VARCHAR(20) NOT NULL,
    campo            TEXT        NOT NULL,
    valor_tribunal   TEXT,
    valor_hub        TEXT,
    criado_em        TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolvido_em     TIMESTAMPTZ,
    resolucao        TEXT
);

-- 8. Total pago sempre calculado, nunca acumulado -------------------------------------
CREATE VIEW total_pago_por_precatorio AS
SELECT pr.id,
       pr.numero_formatado,
       pr.valor_face,
       COALESCE(SUM(CASE pg.tipo WHEN 'estorno' THEN -pg.valor ELSE pg.valor END), 0) AS total_pago,
       COUNT(pg.id) AS eventos
FROM precatorio AS pr
LEFT JOIN pagamento AS pg ON pg.precatorio_id = pr.id
GROUP BY pr.id, pr.numero_formatado, pr.valor_face;

COMMIT;
