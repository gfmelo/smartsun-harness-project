---
id: adr-0008
titulo: "ADR 0008: Validar na WSL antes da VPS HostGator"
tipo: adr
status: aceita
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [docs/VALIDACAO-LOCAL.md, docs/DEPLOY.md]
relacionados: [decisoes]
tags: [adr]
---

# ADR 0008: Validar na WSL antes da VPS HostGator

**Decidido por:** Glaucio, 13/dez/2026.

## Contexto
A VPS da HostGator ainda não estava pronta (backup desligado, domínio a definir).

## Decisão
Validar primeiro numa WSL (`harness-vps`, Ubuntu 24.04) com a mesma configuração, sem domínio e sem HTTPS. Deploy na HostGator adiado.

## Consequências
Guia próprio (`docs/VALIDACAO-LOCAL.md`) e `FOTON_COOKIE_SEGURO=false` só nesse ambiente.

## Alternativas consideradas
Ir direto para a VPS.
