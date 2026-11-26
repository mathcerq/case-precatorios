-- Importação idempotente de um evento de pagamento (usado pelo script, um por evento,
-- dentro de uma transação por arquivo).
--
-- - evento novo: insere
-- - mesmo evento_id com atualizado_em mais novo: atualiza (correção do tribunal)
-- - mesmo evento_id com atualizado_em igual ou mais antigo: não faz nada
--   (é o caso da janela de 7 dias e do operador rodando de novo o mesmo arquivo)
--
-- Parâmetros: $1 precatorio_id, $2 evento_id, $3 tipo, $4 valor, $5 pago_em,
--             $6 atualizado_em, $7 arquivo_id

INSERT INTO pagamento (precatorio_id, evento_id, tipo, valor, pago_em, atualizado_em, arquivo_id)
VALUES ($1, $2, $3, $4, $5, $6, $7)
ON CONFLICT (evento_id) DO UPDATE
SET precatorio_id = EXCLUDED.precatorio_id,
    tipo          = EXCLUDED.tipo,
    valor         = EXCLUDED.valor,
    pago_em       = EXCLUDED.pago_em,
    atualizado_em = EXCLUDED.atualizado_em,
    arquivo_id    = EXCLUDED.arquivo_id
WHERE pagamento.atualizado_em IS NULL
   OR pagamento.atualizado_em < EXCLUDED.atualizado_em;
