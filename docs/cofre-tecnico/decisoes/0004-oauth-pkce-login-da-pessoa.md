---
id: adr-0004
titulo: "ADR 0004: Bots entram por OAuth com PKCE e o login da pessoa"
tipo: adr
status: aceita
versao_foton: "0.4"
atualizado_em: "2026-12-13"
fontes: [src/foton/oauth.py, src/foton/portal.py, docs/OAUTH.md]
relacionados: [decisoes]
tags: [adr]
---

# ADR 0004: Bots entram por OAuth com PKCE e o login da pessoa

**Decidido por:** Glaucio, 13/dez/2026 (substituiu o token gerado no portal).

## Contexto
A primeira versão usava um token fixo por bot no `.env`. Depois se cogitou um token gerado no portal. O Glaucio pediu o mesmo modelo do Brainiac.

## Decisão
OAuth 2.1 Authorization Code com PKCE S256, clientes públicos cadastrados pelo admin, consentimento em `/portal/autorizar`, access de 10 minutos e refresh de 30 dias com rotação. O bot herda o acesso atual da pessoa. Tokens fixos ficam como modo legado.

## Consequências
Revogação por conexão, por cliente ou por pessoa. Clientes precisam suportar OAuth em MCP remoto. Foi preciso anunciar `none` nos métodos de autenticação do token endpoint (remendo no SDK). Aplicativos que só se registram sozinhos (OpenBot) entram pelo registro com aprovação do admin ([ADR 0009](0009-registro-com-aprovacao-do-admin.md)).

## Alternativas consideradas
Token fixo por bot; token gerado no portal por pessoa.
