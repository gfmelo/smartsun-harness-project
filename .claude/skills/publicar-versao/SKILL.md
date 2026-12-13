---
name: publicar-versao
description: Prepara e publica uma nova versão do Fóton (número de versão, histórico, testes, cofre técnico, commit, tag e PR). Usar quando pedirem para fechar, lançar ou publicar uma versão, ou levar o código para a main.
---

# Publicar versão

Versionamento semântico simples: `0.MINOR.PATCH` enquanto não houver produção.
Funcionalidade nova → MINOR; correção → PATCH.

## Passos

1. **Estado limpo:** `git status` sem arquivos soltos; branch atualizado com o remoto.
2. **Testes:** `pytest -q` todo verde. Se mexeu em segurança, rode a skill `revisar-seguranca`.
3. **Número de versão** nos dois lugares (precisam ser iguais):
   - `pyproject.toml` → `version = "X.Y.Z"`
   - `src/foton/__init__.py` → `__version__ = "X.Y.Z"`
4. **Histórico:** nova seção no topo de `docs/cofre-tecnico/historico-de-versoes.md` com data e
   commits. Atualize `versao_foton` nas notas que mudaram (skill `atualizar-cofre-tecnico`).
5. **Commit:** `Versão X.Y.Z: <resumo>`.
6. **Confirmação:** pergunte ao Glaucio antes de qualquer push, tag remota ou PR. Diga o que vai
   subir e para onde.
7. Com o ok: push do branch, tag `vX.Y.Z` e, se for para a `main`, PR com o resumo do histórico.
8. **Implantação:** WSL (skill `validar-na-wsl`) antes da VPS. Na VPS:
   `cd ~/foton && deploy/backup.sh && git pull && docker compose up -d --build`, depois `curl /saude`
   deve mostrar a versão nova. Mudança de esquema: rode `deploy/backup.sh` antes.

## Nunca

- Publicar com teste vermelho ou pulando teste.
- Subir `.env`, banco, `estrutura.yaml` real ou rotinas da SmartSun.
- Force-push em branch que outra sessão usa.
