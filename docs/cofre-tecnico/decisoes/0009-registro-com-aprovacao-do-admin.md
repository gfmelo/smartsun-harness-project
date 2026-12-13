---
id: adr-0009
titulo: "ADR 0009: Registro de aplicativos com aprovação do admin"
tipo: adr
status: aceita
versao_foton: "0.4"
atualizado_em: "2026-12-13"
fontes: [src/foton/oauth.py, src/foton/base.py, src/foton/config.py, docs/OAUTH.md]
relacionados: [decisoes, fluxo-oauth, seguranca]
tags: [adr, oauth]
---

# ADR 0009: Registro de aplicativos com aprovação do admin

**Decidido por:** Glaucio, 13/dez/2026 (antes da VPS, o registro aberto usado na WSL daria lugar a um registro com aprovação do admin).

## Contexto
O OpenBot só conecta com registro dinâmico (RFC 7591). Na v0.3 isso exigia `FOTON_OAUTH_REGISTRO_ABERTO=true`, que deixa qualquer site se registrar como cliente. Na validação, o OpenBot também mostrou que faz `POST /register` a cada login sem guardar o `client_id`.

## Decisão
`FOTON_OAUTH_REGISTRO=fechado|aprovacao|aberto`, padrão `fechado`; VPS e WSL usam `aprovacao`. O aplicativo que se registra nasce aguardando; até o admin aprovar no portal, `/authorize` mostra a página "Aplicativo aguardando aprovação". Um novo registro com o mesmo nome e as mesmas URIs de retorno (localhost = 127.0.0.1) recebe o cliente já existente.

## Consequências
Uma aprovação por aplicativo basta. Mudar a porta de retorno cria um aplicativo novo para aprovar. No máximo 20 aguardando; os não aprovados somem em 7 dias.

## Alternativas consideradas
Registro aberto na VPS (recusado: qualquer site vira cliente). `client_id` fixo para o OpenBot (não testado; só serve se o OpenBot aceitar um `client_id` informado).
