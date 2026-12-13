---
id: modelo-nota
titulo: Modelo de nota técnica
tipo: modelo
status: publicado
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: []
relacionados: [indice]
tags: [modelo]
---

# Modelo de nota técnica

Copie o bloco abaixo para criar uma nota nova. O nome do arquivo é o `id` com `.md`.

```markdown
---
id: <id-curto-sem-acento>            # igual ao nome do arquivo
titulo: <Título legível>
tipo: <arquitetura | referencia | fluxo | guia | adr | pendencias | glossario | indice | modelo>
status: <rascunho | publicado | obsoleto>   # ADR: proposta | aceita | substituida
versao_foton: "<versão do código que a nota descreve, ex.: 0.3>"
atualizado_em: "AAAA-MM-DD"
fontes: [<arquivos do repo que a nota descreve, ex.: src/foton/oauth.py>]
relacionados: [<ids de outras notas>]
tags: [<palavras-chave>]
---

# <Título legível>

Uma ou duas frases: o que é e por que importa.

## Como funciona
Fatos verificados no código. Cite arquivo e função quando ajudar
(ex.: `src/foton/base.py`, `Base.buscar`).

## Regras e limites
O que sempre ou nunca acontece. Números (limites, prazos) com a variável que os controla.

## Suposições
- [SUPOSIÇÃO] Escolha ainda não confirmada.

## Lacunas
O que falta ou está inconsistente. Repita em lacunas-e-pendencias.md se for trabalho a fazer.
```

## ADR

ADRs ficam em `decisoes/NNNN-titulo-curto.md` e usam o mesmo frontmatter com
`tipo: adr`, mais as seções **Contexto**, **Decisão**, **Consequências** e
**Alternativas consideradas**. Inclua quem decidiu e quando (ex.: "Glaucio, 13/dez/2026").

## O que nunca vai numa nota

Senhas, tokens, chaves, e-mails ou nomes reais de clientes e fornecedores, dados
bancários, IPs e portas da VPS, conteúdo das rotinas da SmartSun. Use marcadores
como `<DOMINIO>`, `<SEU_EMAIL>`, `pessoa@exemplo.com`.
