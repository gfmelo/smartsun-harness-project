---
id: adr-0010
titulo: "ADR 0010: Catálogo de bots no Fóton e MCP só para bots cadastrados"
tipo: adr
status: aceita
versao_foton: "0.5"
atualizado_em: "2026-12-14"
fontes: [src/foton/catalogo.py, src/foton/api_agentes.py, src/foton/oauth.py, src/foton/config.py]
relacionados: [decisoes, catalogo-de-agentes, acesso-e-permissoes]
tags: [adr, bots, seguranca]
---

# ADR 0010: Catálogo de bots no Fóton e MCP só para bots cadastrados

**Decidido por:** Glaucio, 14/dez/2026.

## Contexto
Cada pessoa configurava o próprio bot (OpenBot ou GrokBot) à mão, sem padrão. O Glaucio quer
padronizar a empresa: os bots, as skills e as regras vêm de um lugar só, e se atualizam sozinhos.

## Decisão
- O bot é cadastrado no portal; a pessoa recebe uma URL secreta e a entrega ao cliente. Pela URL
  o bot baixa a definição e envia propostas de melhoria.
- No cadastro a pessoa escolhe os nós do Fóton (cofre, setor, atribuição, documento) que o bot
  consome; isso limita a busca no MCP e o manifesto.
- `FOTON_MCP_ACESSO=bots` (padrão): só bots cadastrados usam o MCP (token da URL ou OAuth de um
  aplicativo vinculado a um bot). `aberto` volta ao comportamento da v0.4.
- Propostas são aprovadas no portal pelo admin; bot do tipo `admin` (de dono admin) tem as
  propostas dele aprovadas na hora. Isso é uma exceção explícita do Glaucio à regra "bots nunca
  aprovam" do CLAUDE.md, restrita às propostas sobre a própria definição do bot; aprendizados
  continuam pendentes.
- Regra de ouro: toda memória do bot vem do Fóton; o bot alerta (ou, com admin, pergunta se já quer
  subir) quando pedem memória local.
- Versão por hash do manifesto (ETag), com `lastUpdate` para exibição.

## Consequências
Depois de atualizar para a v0.5, conexões OAuth de pessoas sem bot vinculado e tokens de
`FOTON_TOKENS` deixam de acessar o MCP. O OpenBot já conectado precisa de um bot com o aplicativo
vinculado (portal, Editar cadastro) ou de usar a URL do bot. O token vai no caminho da URL: o log do
uvicorn esconde esse trecho; quem ler o log do proxy veria a URL se o log de acesso fosse ligado.

## Alternativas consideradas
Login e senha da pessoa dentro do bot (recusado: senha fora do portal). OAuth por pessoa para a
distribuição (primeiro desenho; trocado pela URL do bot, que é o fluxo que o Glaucio pediu e
funciona em clientes que não fazem OAuth). Bloquear memória local à força (impossível do servidor).
