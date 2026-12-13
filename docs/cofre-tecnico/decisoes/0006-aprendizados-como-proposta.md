---
id: adr-0006
titulo: "ADR 0006: Aprendizados dos bots entram como proposta com revisão humana"
tipo: adr
status: aceita
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [src/foton/servidor.py, src/foton/cli.py]
relacionados: [decisoes]
tags: [adr]
---

# ADR 0006: Aprendizados dos bots entram como proposta com revisão humana

**Decidido por:** Glaucio, 13/dez/2026.

## Contexto
A proposta comercial prevê bots gravando aprendizados de volta. Conteúdo errado gravado por um bot pode contaminar os outros.

## Decisão
`gravar_aprendizado` cria documento com status `pendente`. Uma pessoa aprova ou rejeita (`foton aprovar|rejeitar`). Por padrão o pendente já aparece na busca, marcado; `FOTON_APRENDIZADO_EXIGE_REVISAO=true` esconde até aprovar. Bots não ingerem, não aprovam e não apagam.

## Consequências
Precisa de uma pessoa revisora (ainda não definida) e de uma tela de revisão no portal (ainda não existe).

## Alternativas consideradas
Publicação automática (como as notas de Engenharia do Brainiac).
