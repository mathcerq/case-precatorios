// Testa sql/001_migracao.sql e sql/002_upsert_pagamento.sql num PostgreSQL de verdade
// (PGlite: PostgreSQL 16 compilado para WebAssembly, sem instalar servidor).
//
// Como rodar (fora do repositório, precisa de Node 18+):
//   mkdir /tmp/pg && cd /tmp/pg && npm install @electric-sql/pglite@0.2.17
//   cp <repo>/sql/testar_migracao.mjs . && node testar_migracao.mjs <caminho do repo>
//
// Não faz parte do programa de limpeza; é só para conferir o SQL do diagnóstico.

import { PGlite } from "@electric-sql/pglite";
import { readFileSync } from "fs";
const P = process.argv[2];
const db = new PGlite();
const q = async (sql, p) => (await db.query(sql, p)).rows;
console.log((await q("select version()"))[0].version.slice(0, 20));
await db.exec(readFileSync(`${P}/case-candidato/schema.sql`, "utf8"));
// dados como o sistema atual teria: número sem máscara (só ele cabe em CHAR(20)) e duplicatas
await db.exec(`
  INSERT INTO precatorio (numero_processo, ente_devedor, valor_face) VALUES
    ('00123451020198260053', 'Município de São Paulo', 45000),
    ('00345673220188260405', 'Estado de São Paulo', 12500);
  INSERT INTO pagamento (precatorio_id, evento_id, tipo, valor, pago_em) VALUES
    (1, 'ev-001', 'pagamento', 15000, '2025-03-10'),
    (1, 'ev-001', 'pagamento', 15500, '2025-03-10'),
    (2, 'ev-006', 'pagamento', 5000, '2025-02-20'),
    (2, 'ev-007', 'estorno',   5000, '2025-02-21');`);
try { await db.exec(`INSERT INTO precatorio (numero_processo, ente_devedor, valor_face) VALUES ('0012345-10.2019.8.26.0053','x',1)`); }
catch (e) { console.log("schema atual, número com máscara:", e.message); }

await db.exec(readFileSync(`${P}/sql/001_migracao.sql`, "utf8"));
console.log("migração aplicada");
await db.exec(`UPDATE precatorio SET apresentado_em = '2025-04-02' WHERE id = 1;
               UPDATE precatorio SET apresentado_em = '2024-02-29' WHERE id = 2;
               INSERT INTO precatorio (numero_processo, ente_devedor, valor_face, apresentado_em)
               VALUES ('00234562120208260053', 'Município de São Paulo', 30000, '2025-04-03');`);
console.table(await q("SELECT numero_formatado, apresentado_em::text, prazo_pagamento::text FROM precatorio ORDER BY id"));
console.table(await q("SELECT evento_id, valor::text FROM pagamento ORDER BY id"));

const upsert = readFileSync(`${P}/sql/002_upsert_pagamento.sql`, "utf8");
await db.exec(`INSERT INTO arquivo_importado (nome, tipo, sha256) VALUES ('pagamentos.json', 'pagamentos', repeat('a', 64))`);
const ev = (id, valor, atualizado) => db.query(upsert, [1, id, "pagamento", valor, "2025-03-10", atualizado, 1]);
await ev("ev-001", 15500, "2025-03-11T09:00:00-03:00");   // preenche atualizado_em
await ev("ev-001", 15000, "2025-03-10T10:00:00-03:00");   // versão antiga chegando depois: ignora
await ev("ev-001", 15500, "2025-03-11T09:00:00-03:00");   // mesmo arquivo de novo: ignora
await ev("ev-002", 2500.50, "2025-04-10T09:00:00-03:00");
await ev("ev-002", 2500.50, "2025-04-10T09:00:00-03:00"); // janela de 7 dias repetindo
console.table(await q("SELECT evento_id, valor::text, atualizado_em::text FROM pagamento ORDER BY evento_id"));
console.table(await q("SELECT numero_formatado, total_pago::text, eventos::int FROM total_pago_por_precatorio ORDER BY id"));
for (const [nome, sql] of [
  ["evento_id duplicado", "INSERT INTO pagamento (precatorio_id, evento_id, tipo, valor, pago_em) VALUES (1,'ev-002','pagamento',1,'2025-01-01')"],
  ["valor negativo", "INSERT INTO pagamento (precatorio_id, evento_id, tipo, valor, pago_em) VALUES (1,'ev-x','pagamento',-200,'2025-01-01')"],
  ["número com máscara", "INSERT INTO precatorio (numero_processo, ente_devedor, valor_face) VALUES ('0012345-10.2019.8.26.0053','x',1)"],
  ["mesmo arquivo duas vezes", "INSERT INTO arquivo_importado (nome, tipo, sha256) VALUES ('outro.json','pagamentos', repeat('a',64))"],
]) { try { await db.exec(sql); console.log("ERRO: aceitou", nome); } catch (e) { console.log(`barrado (${nome}):`, e.message); } }
await db.exec(`INSERT INTO evento_quarentena (arquivo_id, linha, evento_id, conteudo, destino, motivos)
               VALUES (1, 34, 'ev-004', '{"valor": null}', 'duvida', ARRAY['valor ausente (null)'])`);
console.log("quarentena pendente:", (await q("SELECT count(*)::int AS n FROM evento_quarentena WHERE resolvido_em IS NULL"))[0].n);
