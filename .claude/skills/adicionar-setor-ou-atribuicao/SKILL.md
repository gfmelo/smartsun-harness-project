---
name: adicionar-setor-ou-atribuicao
description: Adiciona ou renomeia um cofre, setor ou atribuição no Fóton (estrutura declarada, pastas de conhecimento, LEIA-MEs, acessos das pessoas e documentação). Usar quando a SmartSun criar uma área nova, como o cofre Comercial ou uma atribuição nova no Financeiro.
---

# Adicionar cofre, setor ou atribuição

Hierarquia: cofre > setor > atribuição (atribuição sempre ligada a um setor). Ver
`docs/cofre-tecnico/acesso-e-permissoes.md`. Nenhuma mudança de código é necessária.

## Antes

Confirme com o Glaucio: nome de exibição (com acento), em qual cofre/setor fica, e quem terá acesso.
Chave = nome normalizado: minúsculas, sem acento, hífen (`Contas a Receber` → `contas-a-receber`).

## Passos

1. **Estrutura declarada (fora do Git):** edite o `estrutura.yaml` real
   (arquivos do projeto `foton-mcp/estrutura.yaml` e, na máquina, `~/foton/dados/estrutura.yaml`):
   ```yaml
   cofres:
     administrativo:
       nome: Administrativo
       setores:
         financeiro:
           nome: Financeiro
           atribuicoes:
             contas-a-receber: Contas a receber
   ```
   Cofre novo também entra em `FOTON_COFRES_PREVISTOS` no `.env` se deve aparecer "em breve".
2. **Pasta e LEIA-ME (no Git):** `conhecimento/<cofre>/<setor>/_LEIA-ME.md` com a lista de atribuições
   (sem dados reais; só nomes e uma frase do que é). Cofre novo: `conhecimento/<cofre>/_LEIA-ME.md`.
3. **Exemplo público:** se ajudar a entender, acrescente em `deploy/estrutura.exemplo.yaml`
   (só nomes genéricos).
4. **Sem reinício:** o portal relê o YAML quando o arquivo muda (`EstruturaDeclarada`). Só
   mudanças no `.env` (como `FOTON_COFRES_PREVISTOS`) pedem `docker compose up -d`.
5. **Acessos:** dar a quem precisa, no portal (Conta ▾ > Usuários e acessos) ou
   `foton usuario editar <email> --acesso <cofre>/<setor>/<atribuicao>`.
6. **Rotinas:** a equipe escreve as rotinas da atribuição (skill `escrever-rotina`) e elas são
   ingeridas com `foton ingerir /conhecimento`.
7. **Documentação:** `README.md` (árvore), `docs/cofre-tecnico/acesso-e-permissoes.md` e ADR 0003
   se for um cofre novo ou mudança de modelo; memória do projeto.

## Renomear

Renomear a chave muda a classificação: mova a pasta, rode `foton ingerir` (os documentos antigos
saem e entram com a chave nova) e corrija o `acesso` das pessoas. Aprendizados já gravados com a
chave antiga não mudam sozinhos: avise o Glaucio.
