---
id: adr-0001
titulo: "ADR 0001: Python, SDK MCP oficial, SQLite e embeddings locais"
tipo: adr
status: aceita
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [src/foton/base.py, src/foton/embeddings.py, pyproject.toml]
relacionados: [decisoes]
tags: [adr]
---

# ADR 0001: Python, SDK MCP oficial, SQLite e embeddings locais

**Decidido por:** proposta na v0.1 como [SUPOSIÇÃO] (docs/SUPOSICOES.md, item 1); o Glaucio decidiu manter o SQLite em 13/dez/2026. Python e embeddings locais seguem sem confirmação explícita.

## Contexto
O Fóton precisa de um servidor MCP com busca em português numa VPS pequena (4 vCPU, 8 GB), operado por pouca gente e sem orçamento para serviços pagos.

## Decisão
Python 3.11+, SDK oficial `mcp` 2.x (`MCPServer`), SQLite com `sqlite-vec` (vetores) e FTS5 (palavras), embeddings `fastembed` em CPU com o modelo multilingual MiniLM (384 dimensões). Nenhum dado sai da VPS.

## Consequências
Operação simples (um arquivo de banco, backup = copiar `dados/`). Qualidade de embedding inferior a APIs pagas. Trocar de modelo exige reindexar.

## Alternativas consideradas
Postgres + pgvector ou Qdrant (mais peças para operar); embeddings por API (OpenAI, Voyage) com custo e dados saindo da VPS.
