---
name: revisar-aprendizados
description: Conduz a revisão humana dos aprendizados que os agentes gravaram no Fóton (status pendente), preparando um parecer por item para a pessoa aprovar ou rejeitar. Usar quando pedirem para revisar, aprovar ou limpar aprendizados pendentes.
---

# Revisar aprendizados

Aprendizados entram como `pendente` (ADR 0006). Quem aprova ou rejeita é **sempre uma pessoa**;
o agente só prepara o parecer. A revisão hoje é pela CLI (o portal só mostra).

## Passos

1. Listar: `docker compose exec foton foton listar --origem aprendizado --status pendente`
2. Para cada um: `foton ver <id>` e busque os relacionados
   (`foton buscar "<titulo>" --setor <setor>`).
3. Parecer por item, numa tabela:

   | id | título | atribuição | parecer | motivo |
   |---|---|---|---|---|

   - **Aprovar:** fato novo, específico, coerente com a rotina, com fonte.
   - **Rejeitar:** duplicado, vago, contradiz a rotina sem justificativa, contém dado sensível,
     teste (`[carga]`), ou fora da atribuição certa.
   - **Virar mudança na rotina:** se corrige a rotina, sugerir que o responsável atualize o
     documento (e então rejeitar o aprendizado para não ficar duplicado).
4. Mostrar a tabela à pessoa revisora e esperar a decisão de cada item.
5. Aplicar só o que a pessoa decidiu: `foton aprovar <id>` ou `foton rejeitar <id>`.

## Nunca

Aprovar ou rejeitar sem a decisão da pessoa. Copiar o conteúdo dos aprendizados para o Git
ou para fora do projeto (é conteúdo da SmartSun).
