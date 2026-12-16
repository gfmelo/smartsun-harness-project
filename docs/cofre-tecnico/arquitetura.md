---
id: arquitetura
titulo: Arquitetura do Fóton
tipo: arquitetura
status: publicado
versao_foton: "0.5"
atualizado_em: "2026-12-14"
fontes: [src/foton/servidor.py, src/foton/portal.py, src/foton/oauth.py, src/foton/auth.py, src/foton/base.py, src/foton/cli.py, docker-compose.yml, Dockerfile, src/foton/api_agentes.py, src/foton/catalogo.py, src/foton/base_agentes.py]
relacionados: [modelo-de-dados, ferramentas-mcp, fluxo-oauth, portal-web, operacao-e-deploy]
tags: [arquitetura, mcp, rag, portal]
---

# Arquitetura do Fóton

O Fóton é **um único processo Python** que serve três públicos: os agentes (MCP),
as pessoas (portal web) e o administrador (linha de comando). Tudo fica num
único arquivo SQLite. A escolha favorece operação simples numa VPS pequena
(4 vCPU, 8 GB) em vez de escala horizontal.

## Componentes

```
                 ┌───────────────────────── processo foton (uvicorn) ─────────────────────────┐
Agentes (MCP) ────▶ │ LimitePorAgente ─▶ app MCP (SDK mcp 2.x, MCPServer)                           │
  /mcp, OAuth    │                 ├─ ferramentas (servidor.py)                                │
                 │                 └─ servidor OAuth (oauth.py: FotonOAuth)                   │
Pessoas ───────▶ │ portal (Starlette, portal.py) + arquivos estáticos (portal_web/)          │
  /, /portal,    │                                                                            │
  /api/v1        │            Base (base.py) ── SQLite WAL + sqlite-vec + FTS5 ── dados/foton.db │
                 │                 └─ Embedder (fastembed, CPU)                               │
                 └────────────────────────────────────────────────────────────────────────────┘
Admin (CLI) ───▶ foton ingerir | usuario | cliente | conexao | aprovar | rejeitar ... (cli.py)
```

| Módulo | Papel |
|---|---|
| `cli.py` | Ponto de entrada `foton`. Sobe o servidor (`servir`, HTTP ou `--stdio`) e faz toda a administração |
| `config.py` | `Config.do_ambiente()` lê as variáveis `FOTON_*`; `Agente` representa quem chama (acesso e escopo) |
| `servidor.py` | Cria o `MCPServer`, as 9 ferramentas, a rota `/saude` e o app HTTP que junta MCP, portal e URL dos agentes |
| `api_agentes.py` | URL do agente (`/a/<token>`): manifesto, pacote, estado, propostas e o MCP do agente |
| `catalogo.py` | Definição neutra, regra de ouro, manifesto, adaptadores por cliente e propostas ([Catálogo de agentes](catalogo-de-agentes.md)) |
| `base_agentes.py` | Tabelas e métodos de agentes, versões e propostas (mixin da `Base`) |
| `oauth.py` | `FotonOAuth`: implementa o provedor OAuth do SDK do MCP sobre a `Base` |
| `auth.py` | Token legado (`FOTON_TOKENS`) e limite de requisições por token (`LimitePorAgente`) |
| `portal.py` | App Starlette do portal: login por cookie, API `/api/v1`, administração, consentimento OAuth, `gerar_skill` |
| `portal_web/` | HTML, CSS e JS do portal (sem framework, sem scripts de terceiros) |
| `base.py` | Toda a persistência: documentos, trechos, vetores, usuários, sessões, OAuth, auditoria |
| `ingestao.py`, `leitores.py`, `trechos.py` | Leitura de md/txt/pdf/docx, cabeçalho YAML, divisão em trechos |
| `embeddings.py` | `FastEmbedder` (modelo real) e `HashEmbedder` (testes, sem rede) |

## Roteamento HTTP

`criar_app_http` (em `servidor.py`) devolve uma função ASGI que despacha:

| Caminho | Vai para | Credencial |
|---|---|---|
| `/`, `/portal/*`, `/api/v1/*` | portal | cookie `foton_sessao` |
| `/mcp` | MCP (passando pelo `LimitePorAgente`) | Bearer: token da URL do agente (`ftag_...`) ou OAuth de aplicativo vinculado a agente; token legado e OAuth sem agente só com `FOTON_MCP_ACESSO=aberto` |
| `/a/<token>`, `/a/<token>/pacote`, `/estado`, `/propostas` | `api_agentes.py` | token na URL (256 bits, só o sha256 no banco) |
| `/a/<token>/mcp` | MCP, com o token reescrito como Bearer em `/mcp` | token na URL |
| `/authorize`, `/token`, `/revoke`, `/register`, `/.well-known/*` | SDK do MCP (OAuth) | PKCE |
| `/saude` | MCP (rota livre) | nenhuma |

O lifespan sempre vai para o app do MCP, que mantém o gerenciador de sessões
Streamable HTTP. Uma credencial não abre a outra área: o cookie não vale em `/mcp`
e o Bearer não vale no portal.

## Concorrência

- Uma conexão SQLite de **escrita** e uma de **leitura**, cada uma com sua trava.
  Testar uma conexão por thread deixou tudo cerca de 10 vezes mais lento por causa das
  travas do WAL (ver [ADR 0002](decisoes/0002-sqlite-wal-processo-unico.md)).
- O cálculo de embeddings tem um semáforo (`FOTON_EMBEDDINGS_SIMULTANEOS`, padrão 2):
  o modelo já usa várias threads e mais cálculos juntos só disputam CPU.
- As rotas assíncronas chamam a `Base` com `run_in_threadpool`.
- Limites de taxa e tentativas de login ficam **em memória**: valem para um processo.
  Mais de um processo ou réplica exigiria mover isso para o banco.

## Implantação

Imagem Docker (`python:3.12-slim`, usuário 1000), volume `dados/` (banco + cache do
modelo) e `conhecimento/` (somente leitura). Porta 8000 só em `127.0.0.1`. Na VPS, o
Caddy (perfil `https` do compose) termina o HTTPS. Detalhes em
[Operação e deploy](operacao-e-deploy.md).

## Lacunas

- Um processo só: sem alta disponibilidade. Aceito para 15+ agentes (medido).
