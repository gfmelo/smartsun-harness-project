---
id: configuracao
titulo: Configuração e linha de comando
tipo: referencia
status: publicado
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [src/foton/config.py, src/foton/cli.py, .env.example, Dockerfile]
relacionados: [operacao-e-deploy, acesso-e-permissoes, fluxo-oauth]
tags: [configuracao, env, cli]
---

# Configuração e linha de comando

Toda configuração vem de variáveis de ambiente (`Config.do_ambiente`). Na VPS e na WSL elas
ficam no `.env` (permissão 600, fora do Git). Modelo comentado: `.env.example`.

## Variáveis

| Variável | Padrão | Para quê |
|---|---|---|
| `FOTON_BANCO` | `dados/foton.db` (`/dados/foton.db` na imagem) | arquivo SQLite |
| `FOTON_HOST` / `FOTON_PORTA` | `127.0.0.1` / `8000` (`0.0.0.0` na imagem) | onde o uvicorn escuta |
| `FOTON_MODELO_EMBEDDINGS` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | modelo; `hash` só para testes |
| `FOTON_EMBEDDINGS_SIMULTANEOS` | `2` | cálculos de embedding ao mesmo tempo |
| `FOTON_TAMANHO_TRECHO` / `FOTON_SOBREPOSICAO` | `1200` / `200` | divisão em trechos (mudar exige reingerir) |
| `FOTON_COFRE_PADRAO` | `administrativo` | cofre quando ninguém informa |
| `FOTON_COFRES_PREVISTOS` | `administrativo,comercial,diretoria` | cofres "em breve" no portal |
| `FOTON_ESTRUTURA` | vazio | YAML de cofres > setores > atribuições (na VPS: `/dados/estrutura.yaml`) |
| `FOTON_URL_PUBLICA` | vazio | URL mostrada no portal e emissor OAuth (sem ela: `http://localhost:<porta>`) |
| `FOTON_COOKIE_SEGURO` | `true` | cookie só por HTTPS; `false` só em teste local |
| `FOTON_DOMINIO` | vazio | domínio do Caddy |
| `FOTON_HOSTS_PERMITIDOS` | vazio | liga a proteção de DNS rebinding; inclua `127.0.0.1:*` para testes locais |
| `FOTON_TOKENS` | vazio | modo legado `nome:token:cofre1\|cofre2,...` |
| `FOTON_REQUISICOES_POR_MINUTO` | `120` | limite por token em `/mcp` |
| `FOTON_APRENDIZADOS_POR_DIA` | `50` | limite por bot |
| `FOTON_APRENDIZADO_EXIGE_REVISAO` | `false` | `true` esconde pendentes da busca |
| `FOTON_OAUTH_ACCESS_SEGUNDOS` | `600` | vida do access token |
| `FOTON_OAUTH_REFRESH_DIAS` | `30` | vida do refresh (`0` = sem expiração) |
| `FOTON_OAUTH_REGISTRO_ABERTO` | `false` | registro dinâmico de clientes |
| `HF_TOKEN` | vazio | token de leitura do Hugging Face (evita 429 no download do modelo) |

Ao criar uma variável nova: campo em `Config`, leitura em `do_ambiente`, linha comentada
no `.env.example`, linha nesta tabela.

## CLI `foton`

| Comando | Faz |
|---|---|
| `servir [--stdio]` | sobe HTTP (MCP + portal) ou stdio |
| `ingerir <pasta> [--manter-ausentes]` | indexa documentos |
| `buscar "<pergunta>" [--cofre --setor --atribuicao --limite]` | testa a busca |
| `estrutura` | árvore com contagens |
| `listar [--cofre --origem --status]`, `ver <id>` | consulta documentos |
| `aprovar <id>`, `rejeitar <id>` | revisão de aprendizados |
| `gerar-token` | token aleatório para o modo legado |
| `usuario criar <email> --nome [--acesso --cofres --admin]` | cria ou troca a senha (pedida no terminal) |
| `usuario editar <email> [--nome --papel --acesso]`, `usuario listar`, `usuario desativar <email>` | contas |
| `cliente criar <client_id> --nome --redirect <uri> [...]`, `cliente listar`, `cliente desativar` | clientes OAuth |
| `conexao listar [email]`, `conexao revogar <id>` | conexões OAuth |
| `auditoria [--limite]` | últimas ações |

Na VPS ou na WSL, prefixe com `docker compose exec foton`.
