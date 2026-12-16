---
id: adr-0012
titulo: "ADR 0012: Bots submetem bots ao portal, sempre com aprovação humana"
tipo: adr
status: aceita
versao_foton: "0.7"
atualizado_em: "2026-12-14"
fontes: [src/foton/servidor.py, src/foton/catalogo.py, src/foton/portal.py]
relacionados: [decisoes, catalogo-de-agentes, seguranca, adr-0010]
tags: [adr, bots, aprovacao]
---

# ADR 0012: Bots submetem bots ao portal, sempre com aprovação humana

**Decidido por:** Glaucio, 14/dez/2026 (após o primeiro teste com o OpenBot).

## Contexto
O Glaucio pediu a um bot admin que cadastrasse um bot novo (Leitor Financeiro, que lê e-mails) e o bot não
tinha ferramenta para isso. O fluxo esperado: a pessoa pede, o bot cria o agente no OpenBot ou GrokBot e submete
o cadastro ao Fóton sem cadastro manual.

## Decisão
- Ferramenta MCP `submeter_bot`. Qualquer bot cadastrado pode submeter; o cadastro nasce `aguardando` (sem
  URL, sem token, sem gravação) e um administrador aprova no portal, quando escolhe ou confere o que o bot consome.
- Aprovado na hora só quando quem submete é bot `admin` e a pessoa por trás também é admin (mesma lógica do
  [ADR 0010](0010-catalogo-de-bots-e-mcp-so-para-bots.md), agora para o cadastro). A resposta traz a URL: o bot deve
  colocá-la direto no agente, sem mostrá-la no chat.
- Tipo `admin` só para pessoa admin; o consumo é limitado ao que a pessoa já lê; sem segredos; até 5 pendentes por
  pessoa. Tudo auditado (`bot.submissao`, `bot.aprovar`, `bot.recusar`).
- Erros voltam como `ok=false` com `o_que_fazer` e `exemplo_correto`, para o bot ajudar a pessoa a acertar.

## Consequências
- Risco aceito: no caminho automático a URL do bot novo passa pelo resultado da ferramenta e pode aparecer na
  conversa do cliente. Mitigação: instrução ao bot e troca de URL no portal.
- Depende de o OpenBot ou GrokBot conseguir criar agentes sozinho (a confirmar).
