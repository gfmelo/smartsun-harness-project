# Fóton: instruções para o Claude Code

Fóton é o servidor MCP com base de conhecimento (RAG) e portal web da SmartSun.
Comece pelo cofre técnico: [docs/cofre-tecnico/README.md](docs/cofre-tecnico/README.md).

## Regras

- Escreva em português (código, docs, mensagens de commit).
- O repositório é **público**: nunca adicione rotinas ou dados reais da SmartSun, `.env`,
  `estrutura.yaml` real, banco, senhas, tokens, e-mails reais, IP ou porta da VPS.
- Peça confirmação ao Glaucio antes de push, tag ou PR.
- Toda mudança de comportamento vem com teste (`pytest -q`, sem rede, embedder `hash`).
- Toda mudança atualiza o cofre técnico no mesmo commit (skill `atualizar-cofre-tecnico`).
- Agentes nunca ganham poder de ingerir, aprovar, rejeitar ou apagar. Nada de dinheiro sem aprovação humana.

## Skills (.claude/skills)

| Skill | Quando |
|---|---|
| `atualizar-cofre-tecnico` | depois de qualquer mudança de código, deploy ou decisão |
| `revisar-seguranca` | antes de commit/push que toque em autenticação, permissões, banco ou deploy |
| `validar-na-wsl` | testar localmente e validar na WSL harness-vps |
| `publicar-versao` | fechar uma versão, levar para a main |
| `adicionar-setor-ou-atribuicao` | área nova da empresa (cofre, setor, atribuição) |
| `escrever-rotina` | documentar uma rotina da equipe no modelo |
| `revisar-aprendizados` | preparar a revisão humana dos aprendizados pendentes |
| `evoluir-esquema-do-banco` | antes de mudar tabelas do SQLite |

## Agentes (.claude/agents)

`guardiao-do-cofre-tecnico`, `revisor-de-seguranca` (só leitura), `testador-do-foton`, `revisor-de-rotinas` (só leitura).
