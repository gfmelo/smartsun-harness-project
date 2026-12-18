---
id: modelo-de-dados
titulo: Modelo de dados (SQLite)
tipo: referencia
status: publicado
versao_foton: "0.5"
atualizado_em: "2026-12-13"
fontes: [src/foton/base.py, src/foton/base_agentes.py]
relacionados: [arquitetura, busca-e-ingestao, fluxo-oauth, seguranca]
tags: [sqlite, esquema, migracao]
---

# Modelo de dados (SQLite)

Um arquivo só: `dados/foton.db` (no contêiner, `/dados/foton.db`). Modo WAL,
`foreign_keys=ON`, `busy_timeout=30000`. Extensão `sqlite-vec` carregada em cada conexão.
O esquema é criado e migrado em `Base._criar_esquema()` a cada inicialização.

## Tabelas

### Conhecimento

| Tabela | Conteúdo | Observações |
|---|---|---|
| `meta` | chave/valor | guarda `modelo` e `dimensao` do embedder usado na indexação |
| `documentos` | um registro por arquivo ou aprendizado | `caminho` único; `cofre`, `setor`, `atribuicao`; `origem` = `documento` ou `aprendizado`; `status` = `aprovado`, `pendente` ou `rejeitado`; `autor`; `empresa` (CNPJ da empresa licenciada, v0.10; NULL em áreas isentas); `tags` (JSON); `hash` do conteúdo; `conteudo` completo |
| `trechos` | pedaços de cada documento | `documento_id` (cascade), `ordem`, `secao` (caminho de títulos), `texto` |
| `trechos_fts` | índice FTS5 de `texto` e `secao` | `tokenize='unicode61 remove_diacritics 2'`: busca sem acento acha com acento; `rowid` = id do trecho |
| `trechos_vec` | índice vetorial `vec0` | `embedding float[dim] distance_metric=cosine` + coluna `cofre` para filtrar; `rowid` = id do trecho |
| `empresas` | empresas licenciadas (v0.10) | `cnpj` (14 dígitos, PK, dígito verificador conferido), `razao_social`, `apelido` (único), `ativa`, `criada_em`. Dados reais só no banco da VPS |
| `rotulos` | nomes de exibição | `(tipo, chave)` → `nome`, ex.: `atribuicao/contas-a-pagar` → "Contas a pagar" |

Índices: `documentos_hier (cofre, setor, atribuicao)`, `documentos_autor (autor, origem, criado_em)`,
`trechos_doc (documento_id)`, `documentos_empresa (empresa)`.

### Pessoas e sessões

| Tabela | Conteúdo |
|---|---|
| `usuarios` | `email` (PK), `nome`, `senha` (`scrypt$n$r$p$sal$hash`), `papel` (`admin`/`membro`), `acesso` (JSON `[{cofre, setor?, atribuicao?}]` ou NULL = tudo), `cofres` (legado, substituído por `acesso`), `permissoes` (v0.9, JSON com as áreas liberadas ou NULL = padrão de membro, ver `permissoes.py`), `ativo`, `criado_em` |
| `sessoes` | `id` = **sha256 do cookie** (o valor não é guardado), `email`, `criada_em`, `expira_em` |

### OAuth

| Tabela | Conteúdo |
|---|---|
| `oauth_clientes` | `client_id`, `nome`, `redirect_uris` (JSON, comparação exata), `ativo`, `cadastro` (`admin` ou `automatico`), `aprovado_em`, `aprovado_por` (v0.4; situação = ativo, aguardando ou desativado) |
| `oauth_pedidos` | pedido de `/authorize` aguardando login e consentimento (id aleatório, `params` JSON, expira em 10 min) |
| `oauth_codigos` | `hash` (sha256 do código), `client_id`, `email`, `dados` JSON, `expira_em`; apagado ao ser trocado (uso único) |
| `oauth_conexoes` | um consentimento = uma conexão: `client_id`, `email`, `escopos`, `resource`, `ultimo_uso`, `revogada_em` |
| `oauth_tokens` | `hash` (sha256 do token), `tipo` (`access`/`refresh`), `conexao_id`, `expira_em` (epoch), `revogado` |
| `auditoria` | `quando`, `ator` (e-mail, `cli`, `sistema` ou agente), `acao`, `alvo`, `detalhes` JSON |

### Agentes (v0.5)

| Tabela | Conteúdo |
|---|---|
| `agentes` | (`situacao` também pode ser `aguardando`: cadastrado por um agente, sem token até um admin aprovar) cadastro: `chave` única, `nome`, `dono`, `tipo` (`normal`/`admin`), `cliente`, `consumo` (JSON de nós e documentos), `gravacao` (JSON ou NULL), `situacao` (`ativo`/`pausado`/`arquivado`), `token_hash` (**sha256** da URL; NULL = revogada), `token_prefixo`, `oauth_client_id`, `versao` publicada, último contato e estado informado |
| `agente_versoes` | definição neutra (JSON) de cada versão, `hash`, `nota`, `autor`, `origem` (`cadastro`/`portal`/`proposta`/`reversao`); `UNIQUE(agente_id, numero)`; nunca muda |
| `skills_padrao` | texto ajustado pelo admin das skills que todo agente recebe (`nome`, `conteudo`, `autor`); sem linha = texto padrão do código |
| `agente_propostas` | `titulo`, `descricao`, `definicao` proposta (ou NULL = só texto), `base_versao`, `autor`, `origem` (`agente`/`portal`), `situacao`, quem decidiu e a versão criada |

Ver [Catálogo de agentes](catalogo-de-agentes.md).

## Regras de integridade

- Tokens, códigos e cookies **nunca** são guardados em texto: só o sha256. Um vazamento
  do banco não dá acesso.
- Token válido exige: não revogado, não expirado, conexão não revogada, usuário ativo e
  cliente ativo (`Base.oauth_token`, um único SELECT com JOIN).
- `ultimo_uso` da conexão é gravado no máximo uma vez por minuto (evita escrita a cada chamada).
- O banco recusa abrir se o modelo de embeddings configurado for diferente do registrado em
  `meta` (vetores incompatíveis). Trocar de modelo = apagar o banco e ingerir de novo.
- Não é possível ficar sem administrador ativo; um banco antigo sem admin promove o usuário mais antigo.

## Como migrar o esquema

Não há ferramenta de migração. O padrão em `_criar_esquema` é:

1. `CREATE TABLE IF NOT EXISTS` para tabelas novas.
2. Para coluna nova: ler `PRAGMA table_info(<tabela>)` e fazer `ALTER TABLE ... ADD COLUMN`
   só se ela não existir, com `DEFAULT` que funcione para os registros antigos.
3. Conversões de dados (ex.: `cofres` → `acesso`) logo depois do `ALTER`, dentro da mesma transação.
4. Mudança na tabela virtual `trechos_vec`: apagar e reconstruir com `_reconstruir_vetores()`.

Toda migração precisa de teste que abra um banco no formato antigo. Faça backup antes
de subir uma versão que migra (`deploy/backup.sh`).

## Lacunas

- Limpeza (`Base.limpar`, v0.4): apaga tokens vencidos ou revogados, códigos/pedidos/sessões
  expirados, conexões revogadas há mais de 90 dias, clientes aguardando há mais de 7 dias e
  auditoria mais velha que `FOTON_AUDITORIA_DIAS`. Roda na subida e a cada `FOTON_LIMPEZA_HORAS`.
- A coluna `usuarios.cofres` ficou só por compatibilidade.
