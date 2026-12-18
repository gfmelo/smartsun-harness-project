---
id: configuracao
titulo: Configuração e linha de comando
tipo: referencia
status: publicado
versao_foton: "0.5"
atualizado_em: "2026-12-14"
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
| `FOTON_LICENCA_CONTATO` | vazio | telefone/contato na mensagem "Esta empresa não foi licenciada..." (fica fora do Git) |
| `FOTON_EMPRESAS_ISENTOS` | `comercial` | cofres/setores que a regra de empresa licenciada nunca bloqueia (vendedores); vazio = nenhum |
| `FOTON_COFRES_PREVISTOS` | `administrativo,comercial,diretoria` | cofres "em breve" no portal |
| `FOTON_ESTRUTURA` | vazio | YAML de cofres > setores > atribuições (na VPS: `/dados/estrutura.yaml`) |
| `FOTON_URL_PUBLICA` | vazio | URL mostrada no portal e emissor OAuth (sem ela: `http://localhost:<porta>`) |
| `FOTON_COOKIE_SEGURO` | `true` | cookie só por HTTPS; `true` também na WSL (Caddy dá HTTPS em `https://localhost`) |
| `FOTON_DOMINIO` | vazio | domínio do Caddy (obrigatório no compose); WSL: `localhost`; VPS sem domínio: o IP |
| `FOTON_TLS` | vazio (`padrao`) | só o Caddy lê: `ip` = Let's Encrypt para IP (perfil `shortlived`), `interno` = autoridade do Caddy |
| `FOTON_HOSTS_PERMITIDOS` | vazio | liga a proteção de DNS rebinding; inclua `127.0.0.1:*` para testes locais |
| `FOTON_TOKENS` | vazio | modo legado `nome:token:cofre1\|cofre2,...` |
| `FOTON_REQUISICOES_POR_MINUTO` | `120` | limite por token em `/mcp` |
| `FOTON_APRENDIZADOS_POR_DIA` | `50` | limite por agente |
| `FOTON_APRENDIZADO_EXIGE_REVISAO` | `false` | `true` esconde pendentes da busca |
| `FOTON_OAUTH_ACCESS_SEGUNDOS` | `600` | vida do access token |
| `FOTON_OAUTH_REFRESH_DIAS` | `30` | vida do refresh (`0` = sem expiração) |
| `FOTON_MCP_ACESSO` | `agentes` | quem usa o MCP: `agentes` (só agentes cadastrados no portal: URL do agente ou OAuth de aplicativo vinculado a um agente) ou `aberto` (comportamento da v0.4: qualquer conexão OAuth e tokens de `FOTON_TOKENS`) |
| `FOTON_OAUTH_REGISTRO` | `fechado` | registro dinâmico: `fechado`, `aprovacao` (admin aprova no portal; usado na VPS e na WSL) ou `aberto` (só teste). Sem ela, o antigo `FOTON_OAUTH_REGISTRO_ABERTO=true` vale `aberto` |
| `FOTON_LIMPEZA_HORAS` | `24` | intervalo da limpeza automática do banco (`0` desliga) |
| `FOTON_AUDITORIA_DIAS` | `365` | quanto a auditoria guarda (`0` = para sempre) |
| `FOTON_MODELO_OFFLINE` | `false` | `true` = nunca baixa o modelo, só usa o cache |
| `HF_TOKEN` | vazio | token de leitura do Hugging Face, só para baixar o modelo (o Fóton usa o cache primeiro) |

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
| `cliente criar <client_id> --nome --redirect <uri> [...]`, `cliente listar`, `cliente aprovar <id>`, `cliente desativar <id>` | clientes OAuth (desativar um aguardando = recusar) |
| `conexao listar [email]`, `conexao revogar <id>` | conexões OAuth |
| `auditoria [--limite]` | últimas ações |
| `limpar [--auditoria-dias N]` | limpeza manual (a automática roda dentro do `servir`) |
| `diagnostico` | configuração efetiva sem segredos e alertas; compare WSL e VPS |

Na VPS ou na WSL, prefixe com `docker compose exec foton`.
