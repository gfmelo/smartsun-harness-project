---
id: ferramentas-mcp
titulo: Ferramentas MCP
tipo: referencia
status: publicado
versao_foton: "0.5"
atualizado_em: "2026-12-14"
fontes: [src/foton/servidor.py, src/foton/config.py]
relacionados: [acesso-e-permissoes, busca-e-ingestao, fluxo-oauth]
tags: [mcp, ferramentas, agentes]
---

# Ferramentas MCP

Servidor `MCPServer` do SDK oficial `mcp` 2.x, nome `foton`, transporte Streamable HTTP em
`/mcp` (ou stdio com `foton servir --stdio`). As instruções do servidor (`INSTRUCOES` em
`servidor.py`) pedem ao agente que busque antes de executar uma rotina, cite o título do
documento, trate trechos `pendente` com cautela e grave aprendizados úteis.

## Quem está chamando (`_agente`)

Cada chamada resolve um `Agente` com o acesso **daquele momento**:

| Origem | Acesso |
|---|---|
| Token da URL do agente (`ftag_...`) ou OAuth de aplicativo vinculado a agente | acesso atual da pessoa limitado ao consumo do cadastro (`catalogo.agente_restrito`); nome `agente:<chave>`. Ver [Catálogo de agentes](catalogo-de-agentes.md) |
| Access token OAuth sem agente (só com `FOTON_MCP_ACESSO=aberto`) | acesso atual da pessoa dona da conexão (`Agente.do_acesso`); nome `"<cliente> (<email>)"`; escopos da conexão |
| Token legado de `FOTON_TOKENS` (só com `FOTON_MCP_ACESSO=aberto`) | cofres do `.env`, grava em qualquer lugar desses cofres, todos os escopos |
| stdio (sem cabeçalho) | `AGENTE_LOCAL`: tudo, sem limites (uso local) |

Usuário desativado ou conexão revogada → `PermissionError` na próxima chamada.

## Ferramentas

| Ferramenta | Tipo | Escopo exigido | O que faz |
|---|---|---|---|
| `identidade()` | leitura | `conhecimento:ler` | Nome do agente, dono, cofres de leitura, onde pode gravar, escopos |
| `estrutura_conhecimento()` | leitura | `conhecimento:ler` | Árvore cofre > setor > atribuição com contagem, só dos cofres visíveis |
| `buscar_conhecimento(pergunta, cofre?, setor?, atribuicao?, limite=5, incluir_pendentes=true)` | leitura | `conhecimento:ler` | Busca híbrida; `limite` entre 1 e 20 |
| `ler_documento(documento_id)` | leitura | `conhecimento:ler` | Documento completo; rejeitados e cofres sem acesso respondem "não encontrado" |
| `listar_documentos(cofre?, setor?, atribuicao?, origem?)` | leitura | `conhecimento:ler` | Lista sem os rejeitados |
| `gravar_aprendizado(titulo, conteudo, setor, atribuicao?, cofre?, tags?, fonte?, empresa?)` | escrita | `conhecimento:propor` | Cria documento `aprendizado` com status `pendente`. Recusas (sem lugar de gravação, fora do escopo, segredo, texto curto) voltam como `ok=false` com `o_que_fazer` e `exemplo_correto` |
| `meu_agente()` | leitura | agente cadastrado | Definição publicada, `papel_da_pessoa`, regra de ouro, consumo e documentos |
| `propor_melhoria_agente(titulo, descricao, definicao?)` | escrita | agente cadastrado + `conhecimento:propor` | Proposta de mudança da própria definição; agente `admin` de dono admin é aprovado na hora |
| `propor_documento(titulo, conteudo, setor, atribuicao?, cofre?, tags?, fonte?)` | escrita | `conhecimento:propor` | Propõe uma rotina ou documento novo (origem `rotina`, pasta `rotinas/`), pendente de revisão (aba Revisão de propostas do portal, só admin); grava onde o cadastro do agente permite, inclusive o setor inteiro |
| `submeter_agente(nome, descricao, instrucoes, cliente?, tipo?, consumo?, credenciais?, observacoes?)` | escrita | agente cadastrado | Submete ao portal um agente criado no OpenBot/GrokBot. Fica `aguardando` (sem URL); aprovado na hora só se o agente que submete é `admin` e a pessoa é admin (devolve a URL). Recusas voltam como `ok=false` com `o_que_fazer` e `exemplo_correto` |
| `avisar_memoria_local(resumo)` | escrita | agente cadastrado | Registra na auditoria (`agente.memoria_local`) um pedido de memória local |

O escopo `conhecimento:ler` é exigido pelo SDK em toda chamada a `/mcp`
(`required_scopes`). `conhecimento:propor` é conferido dentro de `gravar_aprendizado`.

## Empresas licenciadas (v0.10)

`listar_empresas` (leitura) devolve as empresas licenciadas, as áreas isentas e a mensagem de licença.
`gravar_aprendizado` e `propor_documento` aceitam `empresa` (CNPJ, razão social ou apelido). Com o cadastro
ligado, sem empresa ou com empresa de fora a gravação volta `ok=false` com a mensagem "Esta empresa não foi
licenciada, entre em contato com o time de desenvolvimento pelo <FOTON_LICENCA_CONTATO>". O cofre `comercial`
(vendedores) nunca é bloqueado. Ver [ADR 0014](decisoes/0014-empresas-licenciadas.md).

## Regras de `gravar_aprendizado`

- Título com 3 ou mais caracteres; conteúdo entre 20 e 20.000 caracteres; setor obrigatório.
- Cofre padrão: `FOTON_COFRE_PADRAO`.
- Só grava onde `Agente.pode_gravar` permite (atribuições da pessoa). Fora disso, o erro lista
  onde o agente pode gravar e sugere chamar `identidade`.
- Máximo de `FOTON_APRENDIZADOS_POR_DIA` (50) por agente por dia UTC (`AGENTE_LOCAL` não tem limite).
- Devolve até 3 documentos relacionados (busca no mesmo cofre e setor), para o revisor comparar.
- Agentes **não** ingerem documentos, não aprovam, não rejeitam e não apagam nada.

## Limites

`LimitePorAgente` aplica `FOTON_REQUISICOES_POR_MINUTO` (120) por token em `POST /mcp`, com
balde de fichas; acima disso responde 429 com `Retry-After`.

## Como adicionar uma ferramenta

1. Declare em `criar_servidor` com `@mcp.tool(annotations=ToolAnnotations(...))`,
   docstring em português (é o que o agente lê) e `ctx: Context | None = None` no fim.
2. Comece com `agente = _agente(ctx)` e restrinja cofres com `_cofres(agente, cofre)`.
3. Se gravar algo, confira um escopo e registre na auditoria.
4. Teste em `tests/test_foton.py` (stdio) e, se depender de OAuth, em `tests/test_oauth.py`.
5. Atualize esta nota, a tabela do `README.md`, a aba Docs do portal e `gerar_skill` em `portal.py`.
