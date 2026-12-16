---
name: validar-na-wsl
description: Roteiro para testar o Fóton localmente (pytest) e validar uma versão na WSL harness-vps com Docker antes de levar para a VPS. Usar quando pedirem para testar, validar, subir na WSL ou conferir se uma mudança funciona de verdade.
---

# Validar na WSL

Guia completo para pessoas: `docs/VALIDACAO-LOCAL.md`. Notas: `docs/cofre-tecnico/testes-e-validacao.md`
e `operacao-e-deploy.md`.

## 1. Testes automáticos (sempre, onde o código estiver)

```bash
python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
pytest -q                       # esperado: todos passando, sem rede
```

Falhou? Corrija e rode só os que falharam até passar; a suíte inteira só no fim.

## 2. Na WSL harness-vps (Ubuntu 24.04, código em ~/foton)

Quem roda os comandos é o Glaucio no terminal da WSL, ou uma sessão de Remote Control na máquina dele.
Senhas só no terminal, nunca no chat.

```bash
cd ~/foton
git fetch origin && git status                     # sem mudanças locais pendentes
git pull --no-rebase origin <branch-da-mudanca>
docker compose up -d --build
docker compose logs --tail 50 foton
curl -s http://127.0.0.1:8000/saude                # {"ok":true,"versao":...}
curl -sk https://localhost/saude                   # mesmo resultado pelo Caddy (igual à VPS)
docker compose exec foton foton diagnostico        # sem linhas ATENÇÃO
docker compose exec foton foton estrutura
docker compose exec foton foton buscar "conciliação bancária"
```

Depois, no navegador do Windows: `https://localhost` (login, mapa, busca) e, se a mudança
for no MCP ou no OAuth, no Claude Code: `/mcp` → `foton` → Authenticate → chamar `identidade`.

## 3. Checklist (marque só o que a mudança afeta, mais saúde e login)

- [ ] `/saude` responde com a versão nova
- [ ] login no portal; senha errada recusada
- [ ] mapa e busca mostram o conteúdo esperado
- [ ] `identidade` mostra o e-mail e os escopos certos
- [ ] gravar aprendizado fora da atribuição dá erro; dentro, fica pendente
- [ ] revogar a conexão derruba o agente
- [ ] carga (se mexeu em base.py, busca ou concorrência): `scripts/teste_carga.py` com 15 agentes, 0 erros, anotar p50/p95
- [ ] `deploy/backup.sh` (se mexeu no esquema)

## 4. Registro

Anote o resultado (data, branch/commit, números de carga) em `docs/cofre-tecnico/testes-e-validacao.md`
e tire de `lacunas-e-pendencias.md` o que foi validado. Aprendizados `[carga]` precisam ser rejeitados.

## Problemas comuns

429 do Hugging Face → `HF_TOKEN` ou copiar `dados/cache/fastembed`. Cookie não pega → abrir por `https://localhost`, não pela porta 8000
(nunca desligue `FOTON_COOKIE_SEGURO`: a WSL é cópia da VPS). Aviso de certificado → importar a raiz do Caddy
(passo 4 de `docs/VALIDACAO-LOCAL.md`). `permission denied` em dados → `sudo chown -R 1000:1000 dados`.
