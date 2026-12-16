---
id: adr-0013
titulo: "ADR 0013: Permissões por área no cadastro do usuário; criar bot só com permissão"
tipo: adr
status: aceita
versao_foton: "0.9"
atualizado_em: "2026-12-16"
fontes: [src/foton/permissoes.py, src/foton/portal.py, src/foton/base.py, src/foton/servidor.py, src/foton/oauth.py]
relacionados: [decisoes, acesso-e-permissoes, seguranca, adr-0010, adr-0012]
tags: [adr, permissoes, seguranca, bots]
---

# ADR 0013: Permissões por área no cadastro do usuário

## Contexto

Até a v0.8.2 o portal tinha só dois papéis. A rota `POST /api/v1/bots` exigia apenas login, então
qualquer membro cadastrava bots, e o bot de um membro podia submeter bots novos pelo MCP
(`submeter_bot`, que ficam aguardando o admin). O Glaucio apontou o gap em 16/dez/2026.

## Decisão

Decidido pelo Glaucio em 16/dez/2026: só administradores criam bots, e o cadastro do usuário ganha uma
flag por área do sistema, para permissões personalizáveis. Implementação:

- Coluna `usuarios.permissoes` (JSON, NULL = padrão de membro) e módulo `permissoes.py`.
- O padrão de membro mantém o que ele já fazia, menos criar bots.
- Admin tem todas; quem gerencia usuários sem ser admin não consegue escalar.
- "Bot" passa a se chamar "agente" em tudo (pedido e confirmação do Glaucio no mesmo dia, aceitando descartar as
  conexões atuais): portal, rotas (`/api/v1/agentes`), URL do agente (`/a/<token>`, antes `/b/`), prefixo do token
  (`ftag_`, antes `ftb_`), ferramentas MCP (`meu_agente`, `propor_melhoria_agente`, `submeter_agente`), campos da API,
  chaves de permissão (`agentes_*`), tabelas do banco (`agentes`, `agente_versoes`, `agente_propostas`), módulos e testes.
  Ficam com o nome antigo: os produtos OpenBot e GrokBot (e os valores `openbot`/`grokbot`) e o campo `autonomia_do_bot`
  do modelo de rotina que a equipe preenche. A aba Agentes de exemplo do protótipo (Lúmen, Prisma, Zênite) saiu.

## Consequências

- Membros antigos perdem só `agentes_criar` ao subir a versão.
- O banco é migrado na inicialização (tabelas e colunas renomeadas, permissões salvas e skill `criar-bot` convertidas).
  Todas as URLs de agente antigas deixam de valer: gerar URL nova no portal e trocar no OpenBot/GrokBot. `/b/...`
  responde 410 explicando isso. `FOTON_MCP_ACESSO=bots` continua aceito como sinônimo de `agentes`.
- Agentes já cadastrados por membros continuam cadastrados (com URL nova); o agente de um membro sem `agentes_criar` não submete mais agentes.
- Áreas que eram só de admin (revisão, usuários, aplicativos, auditoria, skills padrão) podem ser delegadas.

## Alternativas

- Só esconder o botão no portal: não fecha o gap (a API continuaria aceitando).
- Mais papéis fixos (ex.: "gestor"): menos flexível do que flags por área.
