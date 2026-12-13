---
id: adr-0005
titulo: "ADR 0005: Agente lê o cofre inteiro e grava só na atribuição do usuário"
tipo: adr
status: aceita
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [src/foton/config.py, src/foton/servidor.py]
relacionados: [decisoes]
tags: [adr]
---

# ADR 0005: Agente lê o cofre inteiro e grava só na atribuição do usuário

**Decidido por:** Glaucio, 13/dez/2026.

## Contexto
Uma pessoa de Contas a pagar precisa consultar regras fiscais, mas não deve alterar o conhecimento de outra atribuição.

## Decisão
O acesso de cada pessoa lista itens `{cofre, setor?, atribuicao?}`. Para leitura vale o cofre inteiro de cada item; para gravar aprendizados, só dentro do item.

## Consequências
Leitura ampla, escrita restrita. Admin lê e grava em tudo.

## Alternativas consideradas
Ler só a própria atribuição; gravar em todo o cofre.
