---
name: atualizar-cofre-tecnico
description: Atualiza o cofre técnico do Fóton (docs/cofre-tecnico/) depois de uma mudança no código, na configuração, no deploy ou numa decisão. Usar ao terminar qualquer alteração em src/, deploy/, docs/, Dockerfile ou docker-compose.yml, e quando o Glaucio tomar uma decisão de arquitetura.
---

# Atualizar o cofre técnico

O cofre técnico é a memória de engenharia do Fóton. Ele descreve o código como ele está,
não como era nem como deveria ser. Atualize no mesmo commit da mudança.

## Passos

1. Veja o que mudou: `git diff --name-only <base>...HEAD` (ou o diff em andamento).
2. Ache as notas afetadas: `grep -l "<arquivo alterado>" docs/cofre-tecnico/*.md docs/cofre-tecnico/decisoes/*.md`
   (o campo `fontes` do frontmatter lista os arquivos que cada nota descreve).
   Se um arquivo novo não aparece em nenhuma nota, inclua-o em `fontes` da nota certa.
3. Para cada nota afetada, leia o código atual e corrija só o que ficou errado.
   Fatos verificados no código; o que não deu para verificar vai como **[SUPOSIÇÃO]**.
   Atualize `atualizado_em` (AAAA-MM-DD) e, se for o caso, `versao_foton`.
4. Decisão nova ou mudada: crie `decisoes/NNNN-titulo.md` (próximo número) com Contexto,
   Decisão, Consequências, Alternativas e **quem decidiu e quando**. ADR antigo não se apaga:
   muda para `status: substituida` e aponta para o novo. Atualize `decisoes/README.md`.
5. Pendência resolvida: tire de `lacunas-e-pendencias.md`. Pendência nova: acrescente com o dono.
6. Versão publicada: acrescente em `historico-de-versoes.md`.
7. Variável `FOTON_*` nova: `configuracao.md` e `.env.example`. Ferramenta MCP nova:
   `ferramentas-mcp.md`, `README.md` e `gerar_skill` em `src/foton/portal.py`.
8. Confira os links relativos: `grep -o "]([^)]*\.md[^)]*)" -r docs/cofre-tecnico` e veja se os arquivos existem.
9. Rode a checagem de segredos da skill `revisar-seguranca` antes do commit.

## Regras

- Português, frases completas, uma nota por assunto, frontmatter do `_modelo-nota.md`.
- Repositório público: nada de dados reais da SmartSun, senhas, tokens, e-mails, IP ou porta da VPS.
- Não invente decisões: decisão só entra como "aceita" se o Glaucio decidiu; senão é `proposta`.
- Se a mudança tornou um guia (`docs/DEPLOY.md`, `docs/VALIDACAO-LOCAL.md`, `docs/PORTAL.md`,
  `docs/OAUTH.md`) errado, corrija o guia também.
