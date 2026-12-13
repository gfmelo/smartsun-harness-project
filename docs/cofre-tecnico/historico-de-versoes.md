---
id: historico-de-versoes
titulo: Histórico de versões
tipo: referencia
status: publicado
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [pyproject.toml, src/foton/__init__.py]
relacionados: [indice, lacunas-e-pendencias]
tags: [versoes, changelog]
---

# Histórico de versões

Versões lógicas do projeto. O número no pacote (`pyproject.toml` e `__init__.py`) ainda é
`0.2.0`; a skill `publicar-versao` alinha isso na próxima publicação.

## v0.3 (13/dez/2026): portal e OAuth

- Portal web: login de pessoas (scrypt, cookie), escolha de cofre, abas Mapa, Skills, Agentes e Docs,
  busca, SKILL.md gerada por cofre (`d0abe83`).
- Mapa com física estilo Obsidian (`50bda8f`).
- Login dos bots por OAuth 2.1 com PKCE e consentimento; papéis admin/membro; acesso por
  cofre/setor/atribuição; conexões revogáveis; auditoria (`48804e7`, `2d7c602`).
- Menu "Conta ▾", consentimento no formato do Brainiac, clientes com cadastro admin ou automático,
  `none` anunciado nos métodos de autenticação do token (`f7b3c5a`, `5f6fe27`, `112d524`, `1b2691c`, `a15c700`, `1a59db3`).
- Guias de deploy na VPS e de validação local; backup; setores Financeiro e Fiscal (`fd8cc7d`, `29ce28d`, `1c1596c`).

## v0.2 (13/dez/2026): cofres

- Hierarquia cofre > setor > atribuição, token por bot com lista de cofres, limites de
  120 req/min e 50 aprendizados/dia, uma conexão de leitura e uma de escrita (`bd13eaf`).

## v0.1 (13/dez/2026): esqueleto

- Servidor MCP com RAG: SQLite + sqlite-vec + FTS5, fastembed em CPU, ingestão de md/txt/pdf/docx,
  cabeçalho YAML do modelo de rotina, aprendizados pendentes, Docker + Caddy (`6602e18`).
