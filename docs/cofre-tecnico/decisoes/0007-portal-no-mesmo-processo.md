---
id: adr-0007
titulo: "ADR 0007: Portal web no mesmo processo, sem framework de frontend"
tipo: adr
status: aceita
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [src/foton/portal.py, src/foton/portal_web/]
relacionados: [decisoes]
tags: [adr]
---

# ADR 0007: Portal web no mesmo processo, sem framework de frontend

**Decidido por:** Glaucio aprovou o protótipo e pediu a implementação em 13/dez/2026.

## Contexto
As pessoas precisam ver o mapa do conhecimento, buscar, autorizar bots e administrar acessos, numa interface parecida com a do Brainiac e com a identidade Fóton.

## Decisão
Portal Starlette servido pelo mesmo uvicorn do MCP, HTML/CSS/JS puros em `portal_web/`, sem build. Login por e-mail e senha com cookie de sessão; contas criadas pelo admin.

## Consequências
Um único deploy. Sem dependências de frontend. Credenciais do portal e do MCP separadas.

## Alternativas consideradas
SPA com React/Vite; portal separado do servidor; login Google/Microsoft.
