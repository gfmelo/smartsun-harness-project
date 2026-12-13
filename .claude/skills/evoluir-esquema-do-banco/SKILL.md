---
name: evoluir-esquema-do-banco
description: Muda o esquema SQLite do Fóton (tabela ou coluna nova, conversão de dados, índice vetorial) com migração segura para bancos já em uso. Usar antes de alterar _criar_esquema em src/foton/base.py.
---

# Evoluir o esquema do banco

Não há ferramenta de migração: `Base._criar_esquema()` roda a cada inicialização e precisa
levar qualquer banco antigo ao formato atual. Ver `docs/cofre-tecnico/modelo-de-dados.md`.

## Padrão

1. Tabela nova: `CREATE TABLE IF NOT EXISTS` dentro do `executescript` correspondente.
2. Coluna nova:
   ```python
   cols = {r[1] for r in db.execute("PRAGMA table_info(<tabela>)")}
   if "<coluna>" not in cols:
       db.execute("ALTER TABLE <tabela> ADD COLUMN <coluna> <tipo> NOT NULL DEFAULT <valor>")
   ```
   O `DEFAULT` precisa fazer sentido para os registros antigos.
3. Conversão de dados logo após o `ALTER`, na mesma transação (`with self._lock_escrita, db:`).
4. `trechos_vec` (tabela virtual): não aceita `ALTER`; apague e reconstrua com `_reconstruir_vetores()`.
5. Valores secretos (tokens, códigos, cookies) só como `hash_texto(...)`.
6. Escritas sempre com `self._lock_escrita` e a conexão `self._escrita`; leituras com `self._ler(...)`.

## Teste obrigatório

Um teste que cria um banco no formato **anterior** (SQL à mão), abre com `Base(...)` e confere
que os dados antigos sobreviveram e a coluna nova existe. Mais o `pytest -q` completo.

## Implantação

Avise na publicação que a versão migra o banco. Antes de subir na WSL ou na VPS:
`deploy/backup.sh`. Atualize `modelo-de-dados.md` (skill `atualizar-cofre-tecnico`).
