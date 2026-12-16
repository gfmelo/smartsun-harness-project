---
id: fluxo-oauth
titulo: Fluxo OAuth dos agentes e agentes
tipo: fluxo
status: publicado
versao_foton: "0.5"
atualizado_em: "2026-12-14"
fontes: [src/foton/oauth.py, src/foton/servidor.py, src/foton/base.py, src/foton/portal.py, src/foton/portal_web/autorizar.html, src/foton/portal_web/autorizar.js, docs/OAUTH.md, src/foton/oauth.py]
relacionados: [acesso-e-permissoes, portal-web, seguranca, modelo-de-dados]
tags: [oauth, pkce, autenticacao, consentimento]
---

# Fluxo OAuth dos agentes e agentes

Os agentes entram com o **login de uma pessoa** do portal, como no Brainiac da Softcom
(ver [ADR 0004](decisoes/0004-oauth-pkce-login-da-pessoa.md)). O agente herda o acesso
da pessoa em cada chamada. Guia de uso: [docs/OAUTH.md](../OAUTH.md).

## Recusa no /mcp com login concluído (v0.8.1)

Com `FOTON_MCP_ACESSO=agentes`, o `/mcp` só aceita um token OAuth de um aplicativo vinculado a um agente **ativo**
(`agentes.oauth_client_id`, situação `ativo`). Sem isso o login termina bem e o primeiro `POST /mcp` dá 401. O motivo
fica na auditoria (`mcp.recusado`) e `foton diagnostico` lista cada aplicativo e o agente vinculado. A conexão de um
aplicativo vinculado recebe os escopos `conhecimento:ler` e `conhecimento:propor`. O `resource` do token não é
validado (`validate_token_resource=False`). Se o cliente se registra de novo (outro `client_id`), o aplicativo novo
precisa ser aprovado e vinculado.

## Sequência

```
Cliente MCP           Fóton (SDK MCP + FotonOAuth)        Portal                 Pessoa
    │ POST /mcp sem token ─▶ 401 + WWW-Authenticate (metadados)
    │ GET /.well-known/oauth-protected-resource/mcp, /.well-known/oauth-authorization-server
    │ GET /authorize (PKCE S256, client_id, redirect_uri, scope, state)
    │                      ─▶ authorize(): grava oauth_pedidos (10 min)
    │                      ─▶ 302 /portal/autorizar?pedido=<id> ─▶ login (e-mail/senha) ◀─ pessoa
    │                                                         GET /api/v1/oauth/pedido
    │                                                         POST /api/v1/oauth/decidir ◀─ Autorizar/Recusar
    │                      ◀─ oauth_decidir(): código (5 min, uso único) ou access_denied
    │ ◀─ redirect_uri?code=…&state=…
    │ POST /token (code + code_verifier) ─▶ cria oauth_conexoes + par de tokens
    │ ◀─ access (fta_…, 10 min) + refresh (ftr_…, 30 dias)
    │ POST /mcp  Authorization: Bearer fta_…
    │ POST /token grant_type=refresh_token ─▶ rotação: refresh antigo revogado, par novo
```

## Pontos de implementação

- `FotonOAuth` implementa o `OAuthAuthorizationServerProvider` do SDK; o SDK cuida das rotas
  `/authorize`, `/token`, `/revoke`, `/register` e dos metadados, e valida o PKCE.
- **Clientes públicos** (sem segredo): `get_client` devolve `token_endpoint_auth_method="none"`.
  O SDK anunciava só `client_secret_post/basic`; `oauth.py` substitui `build_metadata` para
  anunciar também `none` (OpenBot e Claude Code desistiam antes do login). **Atenção ao
  atualizar o SDK `mcp`:** esse remendo depende de `mcp.server.auth.routes.build_metadata`.
- `redirect_uri` precisa coincidir **exatamente** com uma URI cadastrada do cliente.
- Escopos: `conhecimento:ler` (obrigatório) e `conhecimento:propor`. Pedido sem escopo
  válido → `invalid_scope`. Sem escopo no pedido, concede os dois.
- O código de autorização vale 5 minutos e é apagado ao ser trocado (`oauth_consumir_codigo`).
- Refresh de outro cliente é recusado; pedir escopo maior que o concedido → `invalid_scope`.
- Revogar um refresh token revoga a **conexão inteira**.
- `validate_token_resource=False`: o `resource` (RFC 8707) é guardado mas não conferido.
- Tokens legados (`FOTON_TOKENS`) passam por `load_access_token` como último recurso e
  recebem `client_id="legado:<nome>"` com todos os escopos.

## Clientes

| Como entra | Configuração |
|---|---|
| Cadastro pelo admin (padrão) | `foton cliente criar <client_id> --nome ... --redirect <uri>` ou portal > Aplicativos autorizados |
| Registro dinâmico (RFC 7591) | `FOTON_OAUTH_REGISTRO=aprovacao`: o cliente nasce `cadastro=automatico`, `ativo=0` (situação `aguardando`); `get_client` devolve o cliente e `authorize` manda o navegador a `/portal/autorizar?aguardando=1`, que explica o motivo (o OpenBot só mostraria "login recusado" com o erro OAuth); o admin aprova no portal (`POST /api/v1/admin/clientes/{id}/aprovar`, grava `aprovado_em`/`aprovado_por`) ou recusa (apaga). Re-registro (o OpenBot faz `POST /register` a cada login e não guarda o `client_id`): `Base.registrar_oauth_cliente` devolve o cliente automático não desativado com o mesmo nome e as mesmas URIs (localhost = 127.0.0.1), e `register_client` troca o `client_id` da resposta. `aberto`: nasce ativo. Consentimento de cliente automático mostra aviso |

Desde a v0.5, com `FOTON_MCP_ACESSO=agentes`, o token OAuth só vale em `/mcp` se o aplicativo estiver
vinculado a um agente ativo (`agentes.oauth_client_id`, definido por admin em Editar cadastro). O acesso é o
da pessoa que autorizou, limitado ao consumo do agente ([Catálogo de agentes](catalogo-de-agentes.md)).

Exemplos de `client_id` usados na validação: `foton-claude-code` (retorno
`http://localhost:8767/callback`) e `foton-claude-ai` (retornos `https://claude.ai/api/mcp/auth_callback`
e `https://claude.com/api/mcp/auth_callback`). Claude.ai só funciona com HTTPS público.

## Revogação

| Ação | Efeito |
|---|---|
| Pessoa revoga em Minhas conexões | conexão `revogada_em`; tokens param na hora |
| Admin revoga ou `foton conexao revogar <id>` | idem |
| `foton cliente desativar` | desativa o cliente e revoga todas as conexões dele |
| `foton usuario desativar` | encerra sessões; tokens da pessoa deixam de valer (JOIN com `usuarios.ativo`) |

## Suposições e lacunas

- [SUPOSIÇÃO] Refresh de 30 dias (o Brainiac limita a 8 h) porque os agentes rodam sem parar.
- Open Bot e Grok Bot: ainda não confirmado se suportam OAuth em MCP remoto. Se não
  suportarem, usam o modo legado.
- O limite de 120/min é por access token; como o access muda a cada 10 minutos, o balde
  recomeça a cada renovação. Na prática é suficiente contra loop, mas não é por conexão.
