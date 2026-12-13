---
id: ferramentas-mcp
titulo: Ferramentas MCP
tipo: referencia
status: publicado
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [src/foton/servidor.py, src/foton/config.py]
relacionados: [acesso-e-permissoes, busca-e-ingestao, fluxo-oauth]
tags: [mcp, ferramentas, bots]
---

# Ferramentas MCP

Servidor `MCPServer` do SDK oficial `mcp` 2.x, nome `foton`, transporte Streamable HTTP em
`/mcp` (ou stdio com `foton servir --stdio`). As instruções do servidor (`INSTRUCOES` em
`servidor.py`) pedem ao bot que busque antes de executar uma rotina, cite o título do
documento, trate trechos `pendente` com cautela e grave aprendizados úteis.

## Quem está chamando (`_bot`)

Cada chamada resolve um `Bot` com o acesso **daquele momento**:

| Origem | Acesso |
|---|---|
| Access token OAuth | acesso atual da pessoa dona da conexão (`Bot.do_acesso`); nome `"<cliente> (<email>)"`; escopos da conexão |
| Token legado de `FOTON_TOKENS` | cofres do `.env`, grava em qualquer lugar desses cofres, todos os escopos |
| stdio (sem cabeçalho) | `BOT_LOCAL`: tudo, sem limites (uso local) |

Usuário desativado ou conexão revogada → `PermissionError` na próxima chamada.

## Ferramentas

| Ferramenta | Tipo | Escopo exigido | O que faz |
|---|---|---|---|
| `identidade()` | leitura | `conhecimento:ler` | Nome do bot, dono, cofres de leitura, onde pode gravar, escopos |
| `estrutura_conhecimento()` | leitura | `conhecimento:ler` | Árvore cofre > setor > atribuição com contagem, só dos cofres visíveis |
| `buscar_conhecimento(pergunta, cofre?, setor?, atribuicao?, limite=5, incluir_pendentes=true)` | leitura | `conhecimento:ler` | Busca híbrida; `limite` entre 1 e 20 |
| `ler_documento(documento_id)` | leitura | `conhecimento:ler` | Documento completo; rejeitados e cofres sem acesso respondem "não encontrado" |
| `listar_documentos(cofre?, setor?, atribuicao?, origem?)` | leitura | `conhecimento:ler` | Lista sem os rejeitados |
| `gravar_aprendizado(titulo, conteudo, setor, atribuicao?, cofre?, tags?, fonte?)` | escrita | `conhecimento:propor` | Cria documento `aprendizado` com status `pendente` |

O escopo `conhecimento:ler` é exigido pelo SDK em toda chamada a `/mcp`
(`required_scopes`). `conhecimento:propor` é conferido dentro de `gravar_aprendizado`.

## Regras de `gravar_aprendizado`

- Título com 3 ou mais caracteres; conteúdo entre 20 e 20.000 caracteres; setor obrigatório.
- Cofre padrão: `FOTON_COFRE_PADRAO`.
- Só grava onde `Bot.pode_gravar` permite (atribuições da pessoa). Fora disso, o erro lista
  onde o bot pode gravar e sugere chamar `identidade`.
- Máximo de `FOTON_APRENDIZADOS_POR_DIA` (50) por bot por dia UTC (`BOT_LOCAL` não tem limite).
- Devolve até 3 documentos relacionados (busca no mesmo cofre e setor), para o revisor comparar.
- Bots **não** ingerem documentos, não aprovam, não rejeitam e não apagam nada.

## Limites

`LimitePorBot` aplica `FOTON_REQUISICOES_POR_MINUTO` (120) por token em `POST /mcp`, com
balde de fichas; acima disso responde 429 com `Retry-After`.

## Como adicionar uma ferramenta

1. Declare em `criar_servidor` com `@mcp.tool(annotations=ToolAnnotations(...))`,
   docstring em português (é o que o bot lê) e `ctx: Context | None = None` no fim.
2. Comece com `bot = _bot(ctx)` e restrinja cofres com `_cofres(bot, cofre)`.
3. Se gravar algo, confira um escopo e registre na auditoria.
4. Teste em `tests/test_foton.py` (stdio) e, se depender de OAuth, em `tests/test_oauth.py`.
5. Atualize esta nota, a tabela do `README.md`, a aba Docs do portal e `gerar_skill` em `portal.py`.
