---
id: adr-0011
titulo: "ADR 0011: Credenciais ficam no cofre do cliente; o Fóton só declara"
tipo: adr
status: aceita
versao_foton: "0.6"
atualizado_em: "2026-12-14"
fontes: [src/foton/segredos.py, src/foton/catalogo.py, src/foton/base.py]
relacionados: [decisoes, catalogo-de-agentes, seguranca]
tags: [adr, bots, seguranca, credenciais]
---

# ADR 0011: Credenciais ficam no cofre do cliente; o Fóton só declara

**Decidido por:** Glaucio, 14/dez/2026 ("vamos mudar a abordagem, não vamos ter cofre").

## Contexto
Os bots precisam de credenciais (Omie, banco, e-mail). Um cofre dentro do Fóton concentraria os
segredos de todas as máquinas num único alvo, no mesmo banco do conhecimento, e o repositório é público.

## Decisão
- Não existe cofre de credenciais no Fóton. Cada máquina guarda as suas no cofre do OpenBot ou do GrokBot.
- A definição do bot traz a seção "Credenciais necessárias": nome, para que serve, onde obter, escopo
  mínimo recomendado, obrigatória ou opcional. Nunca o valor.
- A regra (`REGRA_CREDENCIAIS`) vai no manifesto, no `AGENTS.md`, nas instruções do MCP e em `meu_bot`:
  pedir antes de operar, guardar só na máquina, do jeito que o próprio cliente decidir, não repetir no chat, não gravar em memória ou
  arquivo, não enviar ao Fóton.
- O servidor recusa texto que pareça conter segredo (definição, propostas, aprendizados, documentos).

## Consequências
- O vazamento de um Fóton não expõe credenciais dos bots.
- O detector é heurístico e a regra é instrução: o Fóton não consegue obrigar o cliente. Como guardar é decisão do
  OpenBot e do GrokBot (Glaucio, 14/dez); o Fóton só instrui a pedir e guardar, sem depender de formato de cofre.
- Bot novo ou antigo sem a lista continua válido (lista vazia).
