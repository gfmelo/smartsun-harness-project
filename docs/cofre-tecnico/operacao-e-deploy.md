---
id: operacao-e-deploy
titulo: Operação e deploy
tipo: guia
status: publicado
versao_foton: "0.3"
atualizado_em: "2026-12-13"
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
| Validação (WSL `harness-vps`) | **em uso** desde 13/dez/2026 | `http://localhost:8000` | Ubuntu 24.04 com systemd, Docker dentro da WSL, código em `~/foton`, sem HTTPS, `FOTON_COOKIE_SEGURO=false` |
| VPS HostGator | **adiado** | `https://<DOMINIO>` | 4 vCPU, 8 GB; Caddy com HTTPS; backup do provedor ainda desligado |

## Imagem e compose

- `Dockerfile`: `python:3.12-slim`, instala o pacote, usuário `foton` (uid 1000), `HF_HOME` e
  `FASTEMBED_CACHE_PATH` em `/dados/cache`, healthcheck em `/saude` (120 s de partida).
- `docker-compose.yml`: serviço `foton` (volumes `./dados:/dados` e `./conhecimento:/conhecimento:ro`,
  porta `127.0.0.1:8000`) e `caddy` no perfil `https` (portas 80 e 443).
- Sem Docker: `deploy/foton.service` (systemd) com virtualenv.

## Operações do dia a dia

| Tarefa | Comando (em `~/foton`) |
|---|---|
| Atualizar código | `git pull origin <branch>` e `docker compose up -d --build` (VPS: `--profile https`) |
| Ver logs | `docker compose logs -f foton` |
| Saúde | `curl -s http://127.0.0.1:8000/saude` |
| Reindexar rotinas | `docker compose exec foton foton ingerir /conhecimento` |
| Revisar aprendizados | `foton listar --origem aprendizado --status pendente`, `foton ver <id>`, `foton aprovar\|rejeitar <id>` |
| Backup | `deploy/backup.sh` (cópia consistente com a API de backup do SQLite + `conhecimento` + `.env`, 14 dias, em `~/backups-foton`) |
| Restaurar | parar o serviço, extrair o `.tar.gz`, renomear `backup-tmp.db` para `dados/foton.db`, subir |

Na WSL o branch em uso é a junção de `claude/project-thread-o5smsh` com `claude/project-thread-ljgd00`
(`git pull origin claude/project-thread-ljgd00`). Quando tudo estiver na `main`, basta `git checkout main`.

## Modelo de embeddings

~500 MB baixados na primeira execução. O download anônimo do Hugging Face deu 429 na validação:
use `HF_TOKEN` no `.env` ou copie `dados/cache/fastembed` de uma máquina que já baixou.
Trocar de modelo exige apagar o banco e ingerir de novo (o banco recusa modelo diferente).

## Números medidos (WSL, 13/dez/2026)

Modelo real, 15 bots, 300 chamadas: 0 erros, p50 152 ms, p95 345 ms, RAM ~690 MiB.
Com embedder de teste: 15 bots p95 ~145 ms; 30 bots p95 ~230 ms.

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| contêiner reiniciando na 1ª subida | download do modelo com 429 |
| `permission denied` em `dados/` | faltou `sudo chown -R 1000:1000 dados` |
| `421`/`400` Invalid Host | `FOTON_HOSTS_PERMITIDOS` sem o domínio (ou sem `127.0.0.1:*`) |
| login não "pega" em http | `FOTON_COOKIE_SEGURO=true` sem HTTPS |
| `401` no bot | token expirado, conexão revogada, usuário desativado ou cliente desativado |
| `429` no bot | mais de 120 chamadas por minuto |
| erro "indexado com o modelo ..." | `FOTON_MODELO_EMBEDDINGS` diferente do usado na indexação |

## Lacunas

- `docs/DEPLOY.md` ainda manda gerar tokens fixos para os bots (passo 4); o caminho normal hoje
  é OAuth (cadastrar clientes com `foton cliente criar`).
- Não há monitoramento nem alerta além do healthcheck do Docker.
- Não há cópia de backup fora da VPS automatizada.
