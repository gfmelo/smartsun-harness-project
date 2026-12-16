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
- No portal, "bots" passam a se chamar "agentes" (só o rótulo; rotas, campos e URLs `/b/` não mudam),
  e a aba Agentes de exemplo do protótipo (Lúmen, Prisma, Zênite) saiu. Pedido do Glaucio no mesmo dia.

## Consequências

- Membros antigos perdem só `bots_criar` ao subir a versão, sem migrar dados.
- Bots já cadastrados por membros continuam funcionando; o bot de um membro sem `bots_criar` não submete mais bots.
- Áreas que eram só de admin (revisão, usuários, aplicativos, auditoria, skills padrão) podem ser delegadas.

## Alternativas

- Só esconder o botão no portal: não fecha o gap (a API continuaria aceitando).
- Mais papéis fixos (ex.: "gestor"): menos flexível do que flags por área.
