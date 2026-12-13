---
id: adr-0002
titulo: "ADR 0002: SQLite com WAL num processo único para 15+ bots"
tipo: adr
status: aceita
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [src/foton/base.py, scripts/teste_carga.py]
relacionados: [decisoes]
tags: [adr]
---

# ADR 0002: SQLite com WAL num processo único para 15+ bots

**Decidido por:** Glaucio, 13/dez/2026 (requisito de 15 ou mais bots simultâneos).

## Contexto
Havia dúvida se o SQLite aguentaria 15 ou mais bots ao mesmo tempo.

## Decisão
Manter SQLite em modo WAL, num único processo, com uma conexão de escrita e uma de leitura, cada uma com trava, e um semáforo para os cálculos de embedding.

## Consequências
Medido: 15 bots com modelo real, 0 erros, p95 345 ms na WSL. Uma conexão por thread foi testada e ficou cerca de 10 vezes mais lenta (travas do WAL). Limites de taxa ficam em memória, o que impede rodar várias réplicas sem mudança.

## Alternativas consideradas
Postgres; uma conexão por thread; vários processos.
