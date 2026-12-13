---
id: adr-0003
titulo: "ADR 0003: Hierarquia cofre > setor > atribuição"
tipo: adr
status: aceita
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [src/foton/ingestao.py, src/foton/base.py, deploy/estrutura.exemplo.yaml]
relacionados: [decisoes]
tags: [adr]
---

# ADR 0003: Hierarquia cofre > setor > atribuição

**Decidido por:** Glaucio, 13/dez/2026.

## Contexto
O conhecimento da SmartSun precisa ser separado por área, como o Brainiac da Softcom separa por cofre > squad > produto.

## Decisão
Três níveis: cofre (Administrativo agora; Comercial e Diretoria depois), setor (Financeiro e Fiscal) e atribuição ligada ao setor (Financeiro: contas-a-pagar, conciliacao-bancaria, usinas, custos-fixos; Fiscal: recebimento-de-documentos, entrada-de-notas, escrituracao-sped). Fiscal corresponde a "Processos" no levantamento financeiro. A hierarquia vem das pastas ou do cabeçalho YAML; nomes de exibição vêm de `FOTON_ESTRUTURA`.

## Consequências
Acesso e gravação podem ser dados por cofre, setor ou atribuição. A estrutura real fica fora do Git.

## Alternativas consideradas
Atribuições ligadas às funções das pessoas (corrigido pelo Glaucio: ficam ligadas ao setor).
