---
id: indice
titulo: Cofre técnico do Fóton
tipo: indice
status: publicado
versao_foton: "0.5"
atualizado_em: "2026-12-14"
fontes: []
relacionados: []
tags: [indice]
---

# Cofre técnico do Fóton

Notas de engenharia sobre o Fóton: o servidor MCP com base de conhecimento (RAG)
e o portal web da SmartSun. É a memória técnica do projeto: o que existe, por que
foi feito assim e o que falta. Quem muda o código atualiza a nota correspondente
no mesmo commit (skill `atualizar-cofre-tecnico`).

Este cofre descreve o **código**. As rotinas da equipe (conteúdo de negócio) não
ficam aqui nem no Git: ficam na VPS, em `conhecimento/`.

## Notas

| Nota | Para quê |
|---|---|
| [Arquitetura](arquitetura.md) | Visão geral: componentes, rotas, processo único |
| [Modelo de dados](modelo-de-dados.md) | Tabelas do SQLite, migrações, o que é guardado em hash |
| [Busca e ingestão (RAG)](busca-e-ingestao.md) | Como os documentos viram trechos e como a busca híbrida funciona |
| [Ferramentas MCP](ferramentas-mcp.md) | As 9 ferramentas que os agentes usam e as regras de cada uma |
| [Catálogo de agentes](catalogo-de-agentes.md) | Cadastro dos agentes, URL do agente, manifesto, propostas e regra de ouro (v0.5) |
| [Fluxo OAuth](fluxo-oauth.md) | Login dos agentes com a conta da pessoa (PKCE, consentimento, tokens) |
| [Portal web](portal-web.md) | Interface das pessoas: telas, API `/api/v1`, administração |
| [Acesso e permissões](acesso-e-permissoes.md) | Cofre > setor > atribuição, papéis, quem lê e quem grava |
| [Segurança](seguranca.md) | Controles existentes e riscos conhecidos |
| [Configuração](configuracao.md) | Todas as variáveis `FOTON_*` e a CLI `foton` |
| [Operação e deploy](operacao-e-deploy.md) | Docker, WSL de validação, VPS, backup, atualização |
| [Testes e validação](testes-e-validacao.md) | Suíte pytest, teste de carga, checklist de validação |
| [Decisões (ADRs)](decisoes/README.md) | Por que cada escolha foi feita |
| [Lacunas e pendências](lacunas-e-pendencias.md) | O que falta, o que está inconsistente, riscos |
| [Glossário](glossario.md) | Termos do projeto |
| [Histórico de versões](historico-de-versoes.md) | O que entrou em cada versão |
| [Modelo de nota](_modelo-nota.md) | Como escrever uma nota nova |

## Estado em 14/dez/2026

- v0.7.0 (inclui v0.6 e v0.5; catálogo de agentes, [nota](catalogo-de-agentes.md)) no branch `claude/project-thread-1eamoe`, a
  partir do branch de deploy da v0.4; em uso na VPS de teste da KingHost. A `main` está vazia (sem PR).
- 68 testes passando com o embedder de teste (`hash`).
- Validado na WSL `harness-vps` (Ubuntu 24.04): saúde, ingestão, busca, portal e
  carga de 15 agentes com o modelo real (0 erros, p50 152 ms, p95 345 ms, ~690 MiB de RAM).
- Deploy na VPS HostGator adiado; ensaio na VPS KingHost feito em 14/dez (v0.5.0).

## Convenções deste cofre

- Português, frases completas, sem dados reais da SmartSun, senhas, tokens ou e-mails reais.
  O repositório é **público**.
- Uma nota por assunto. Cada nota começa com o frontmatter do [modelo](_modelo-nota.md).
- `fontes` lista os arquivos de código que a nota descreve: quando um deles mudar,
  a nota precisa ser revista.
- Itens marcados **[SUPOSIÇÃO]** são escolhas ainda não confirmadas pelo Glaucio.
- Decisões novas viram um ADR em `decisoes/`; decisões antigas não são apagadas,
  ficam com `status: substituida`.
- [SUPOSIÇÃO] O formato do frontmatter segue a ideia das notas de engenharia do
  Brainiac (frontmatter YAML com status editorial e metadados), adaptado ao Fóton.
  Não houve acesso ao modelo exato do Brainiac.
