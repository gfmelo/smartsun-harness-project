---
name: revisar-seguranca
description: Revisa uma mudança do Fóton quanto a segurança (OAuth, sessão do portal, permissões de cofre/atribuição, segredos e dados reais no Git público). Usar antes de commit ou push que toque em oauth.py, auth.py, portal.py, base.py, servidor.py, .gitignore, deploy/ ou docs com exemplos de configuração.
---

# Revisar segurança

Contexto: `docs/cofre-tecnico/seguranca.md` (controles e riscos aceitos) e
`docs/cofre-tecnico/fluxo-oauth.md`. O repositório é **público**.

## 1. Segredos e dados reais (sempre)

```bash
git diff --cached --name-only            # ou: git diff <base>...HEAD --name-only
git diff --cached | grep -nEi "(fta_|ftr_|hf_[a-z0-9]{10,}|senha *[:=]|password|secret|BEGIN .*PRIVATE KEY|token *[:=] *[A-Za-z0-9_-]{16,})"
git diff --cached | grep -nEi "@(gmail|hotmail|outlook|smartsun)\.|[0-9]{1,3}(\.[0-9]{1,3}){3}|cnpj|cpf|ag[eê]ncia|conta corrente"
git ls-files conhecimento | grep -v "_LEIA-ME.md$"   # deve sair vazio
git ls-files | grep -E "(^|/)\.env$|estrutura\.yaml$|\.db$"   # deve sair vazio
```

Qualquer achado: pare e tire do commit. Exemplos usam `<DOMINIO>`, `<SEU_EMAIL>`, `pessoa@exemplo.com`.

## 2. Autenticação e autorização (se tocou no código)

- [ ] Rota nova do portal está em `protegido` ou `so_admin`? Escrita só aceita JSON?
- [ ] Ferramenta MCP nova chama `_agente(ctx)` e `_cofres(...)`? Se grava, confere escopo e `pode_gravar`?
- [ ] O acesso é recalculado a cada chamada (nada de cache do acesso da pessoa)?
- [ ] Tokens, códigos e cookies continuam guardados só como sha256 (`hash_texto`, `_sha`)?
- [ ] `redirect_uri` continua com comparação exata? PKCE continua obrigatório?
- [ ] Revogar conexão, desativar cliente e desativar usuário continuam derrubando os tokens?
- [ ] Último admin continua protegido?
- [ ] Mensagens de erro não revelam se um e-mail existe?
- [ ] CSP e cabeçalhos de `portal.py` intactos? Nenhum script de terceiros?
- [ ] Nada de `FOTON_COOKIE_SEGURO=false`, `FOTON_OAUTH_REGISTRO=aberto` (ou o antigo `FOTON_OAUTH_REGISTRO_ABERTO=true`) como padrão.
- [ ] `.env` fora do backup e da imagem; `deploy/requirements.lock` atualizado se mudou dependência.
- [ ] Agentes continuam sem poder ingerir, aprovar, rejeitar ou apagar.

## 3. Testes

`pytest -q tests/test_oauth.py tests/test_portal.py` e, se tocou nas ferramentas, `tests/test_foton.py`.
Mudança de segurança sem teste novo não está pronta.

## 4. Resultado

Liste os achados por gravidade (bloqueia / corrigir antes da VPS / aceitar e registrar).
Risco aceito vai para a tabela de riscos de `seguranca.md`.
