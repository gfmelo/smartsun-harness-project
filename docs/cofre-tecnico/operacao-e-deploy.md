---
id: operacao-e-deploy
titulo: Operação e deploy
tipo: guia
status: publicado
versao_foton: "0.5"
atualizado_em: "2026-12-14"
fontes: [Dockerfile, docker-compose.yml, deploy/Caddyfile, deploy/backup.sh, deploy/foton.service, docs/DEPLOY.md, docs/VALIDACAO-LOCAL.md]
relacionados: [configuracao, testes-e-validacao, seguranca]
tags: [deploy, docker, wsl, vps, backup]
---

# Operação e deploy

Guias passo a passo: [validação local](../VALIDACAO-LOCAL.md) e [deploy na VPS](../DEPLOY.md).
Esta nota resume o que cada ambiente é e como operar.

## Ambientes

| Ambiente | Situação | Endereço | Observações |
|---|---|---|---|
| Desenvolvimento | qualquer máquina | `foton servir` em `127.0.0.1:8000` | `FOTON_MODELO_EMBEDDINGS=hash` para não baixar o modelo |
| Validação (WSL `harness-vps`) | **em uso** desde 13/dez/2026 | `https://localhost` (e `http://127.0.0.1:8000` para saúde/CLI) | cópia da VPS: mesmo compose, imagem e `.env`; só domínio e certificado mudam (tabela em `docs/VALIDACAO-LOCAL.md`) |
| VPS de teste KingHost | **em uso** desde 14/dez/2026, v0.5.0 (commit `38d8f4f`) | `https://<dominio-da-vps>` | ensaio do deploy da HostGator (2 vCPU, 4 GB); backup diário 03:30; guia fora do Git |
| VPS HostGator | **adiado** | `https://<DOMINIO>` | 4 vCPU, 8 GB; Caddy com HTTPS; backup do provedor ainda desligado |

## Atualizar para a v0.5

Faça `deploy/backup.sh`, troque o branch (`git checkout`), acrescente `FOTON_MCP_ACESSO=agentes` ao `.env`
e rode `docker compose up -d --build`. O banco ganha as tabelas de agentes na subida. **Depois disso,
conexões OAuth sem agente vinculado e `FOTON_TOKENS` param de acessar o MCP**: cadastre os agentes ou
vincule o aplicativo OAuth (ou use `FOTON_MCP_ACESSO=aberto` por um tempo). Para voltar: `git checkout`
do commit anterior e `deploy/restaurar.sh`. Testes de fumaça: `/saude` com a versão nova, `/mcp` sem token
responde 401, `/a/ftag_inexistente...` responde 404.

## Imagem e compose

- `Dockerfile`: `python:3.12.16-slim-bookworm` (versão fixa), dependências de
  `deploy/requirements.lock` (versão e hash, `--require-hashes`), usuário `foton` (uid 1000),
  `HF_HOME` e `FASTEMBED_CACHE_PATH` em `/dados/cache`, healthcheck em `/saude` (120 s de partida).
  Atualizar o lock: comando no topo do `Dockerfile` (usa `uv`).
- `docker-compose.yml`: serviço `foton` (volumes `./dados:/dados` e `./conhecimento:/conhecimento:ro`,
  porta `127.0.0.1:8000`) e `caddy:2.11.9` **sempre** (portas 80 e 443; recebe só `FOTON_DOMINIO` e `FOTON_TLS`,
  não o `.env` inteiro). Logs giram em 5 x 10 MB.
- `deploy/Caddyfile`: HTTPS, HSTS, `nosniff`, `no-referrer`, `default_sni` (navegador não manda SNI para IP); `FOTON_TLS=ip` pede certificado de IP ao Let's Encrypt (perfil `shortlived`) e `interno` usa a autoridade do Caddy. Na WSL (`localhost`) o certificado é da
  autoridade interna do Caddy; a raiz é importada no Windows.
- Sem Docker: `deploy/foton.service` (systemd) com virtualenv.

## Operações do dia a dia

| Tarefa | Comando (em `~/foton`) |
|---|---|
| Atualizar código | `deploy/backup.sh`, `git pull origin <branch>`, `docker compose up -d --build`, `foton diagnostico` |
| Ver logs | `docker compose logs -f foton` |
| Saúde | `curl -s http://127.0.0.1:8000/saude` (ou `/health`, mesmo conteúdo) e `curl -sk https://localhost/saude` na WSL |
| Reindexar rotinas | `docker compose exec foton foton ingerir /conhecimento` |
| Revisar aprendizados | `foton listar --origem aprendizado --status pendente`, `foton ver <id>`, `foton aprovar\|rejeitar <id>` |
| Backup | `deploy/backup.sh`: cópia consistente (API de backup do SQLite + `integrity_check`) + `conhecimento` + `dados/estrutura.yaml`, **sem `.env`**, `.sha256`, 14 dias em `~/backups-foton` (`FOTON_BACKUP_DIR`, `FOTON_BACKUP_DIAS`) |
| Rotina de backup | `deploy/instalar-rotinas.sh` (cron 03:30, idempotente) |
| Restaurar | `deploy/restaurar.sh <arquivo.tar.gz>` (guarda o banco anterior em `dados/foton.db.antes-da-restauracao`) |
| Limpeza do banco | automática no `servir` a cada `FOTON_LIMPEZA_HORAS`; manual `foton limpar` |
| Conferir config | `foton diagnostico` (WSL e VPS devem diferir só em `url_publica` e `hosts_permitidos`) |

WSL e VPS rodam o **mesmo commit** do branch de deploy (hoje `claude/project-thread-4l0wln`, até a
decisão de levar para a `main`).

## Modelo de embeddings

~500 MB em `dados/cache/fastembed`. O Fóton tenta primeiro o cache (`local_files_only`) e só
baixa se faltar; `FOTON_MODELO_OFFLINE=true` proíbe o download. O download anônimo deu 429 na
validação: para a VPS, leve o cache da WSL (`tar` de `dados/cache/fastembed`, passo 4 do DEPLOY.md)
ou use `HF_TOKEN` de leitura.
Trocar de modelo exige apagar o banco e ingerir de novo (o banco recusa modelo diferente).

## Números medidos (WSL, 13/dez/2026)

Modelo real, 15 agentes, 300 chamadas: 0 erros, p50 152 ms, p95 345 ms, RAM ~690 MiB.
Com embedder de teste: 15 agentes p95 ~145 ms; 30 agentes p95 ~230 ms.

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| contêiner reiniciando na 1ª subida | download do modelo com 429 |
| `permission denied` em `dados/` | faltou `sudo chown -R 1000:1000 dados` |
| `421`/`400` Invalid Host | `FOTON_HOSTS_PERMITIDOS` sem o domínio (ou sem `127.0.0.1:*`) |
| login não "pega" em http | `FOTON_COOKIE_SEGURO=true` sem HTTPS: use `https://localhost` (WSL) ou o domínio |
| aviso de certificado na WSL | raiz do Caddy não importada no Windows (passo 4 da validação) |
| página "Aplicativo aguardando aprovação" ao conectar | aprovar o aplicativo no portal e conectar de novo |
| `401` no agente | token expirado, conexão revogada, usuário desativado ou cliente desativado |
| `429` no agente | mais de 120 chamadas por minuto |
| erro "indexado com o modelo ..." | `FOTON_MODELO_EMBEDDINGS` diferente do usado na indexação |

## Lacunas

- Não há monitoramento nem alerta além do healthcheck do Docker.
- Não há cópia de backup fora da VPS automatizada.
