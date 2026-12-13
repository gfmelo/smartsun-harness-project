---
name: escrever-rotina
description: Ajuda a escrever ou revisar um documento de rotina da SmartSun no modelo do Fóton (cabeçalho YAML + 12 seções) para ser ingerido na base. Usar quando alguém da equipe for documentar uma rotina, quando chegar um rascunho de rotina ou quando for preciso converter um Word/PDF de processo para o modelo.
---

# Escrever rotina

As rotinas são o conteúdo da base. **Nunca vão para o Git** (repositório público): ficam nos
arquivos do projeto (pasta `rotinas/`) e na VPS em `conhecimento/<cofre>/<setor>/<atribuição>/`.

## Modelo

Use o `modelo-rotina.md` da pasta `rotinas/` dos arquivos do projeto (exemplo preenchido:
`exemplo-financeiro-contas-a-pagar-diario.md`). Um arquivo = uma rotina. Nome:
`<setor>-<nome-curto>.md`.

Cabeçalho YAML que o Fóton usa na ingestão: `titulo`, `setor`, `palavras_chave` e, se quiser forçar,
`cofre` e `atribuicao` (valem mais que a pasta). Os demais campos (responsável, frequência,
sistemas, `autonomia_do_bot`, status) ficam no texto e ajudam a busca.

## Passos

1. Pergunte à pessoa, na ordem: o que é, quando acontece, entradas, passo a passo (sistema/tela e
   resultado de cada passo), regras (SEMPRE/NUNCA), exceções, quem aprova, saídas, dúvidas.
2. Escreva para alguém novo no primeiro dia: passos curtos, na ordem real.
3. Mantenha os títulos das 12 seções (viram as seções dos trechos na busca).
4. `autonomia_do_bot`: `consultar`, `sugerir` ou `executar_com_aprovacao`. Pagamento, baixa,
   transmissão fiscal e qualquer coisa com dinheiro: **nunca** sem aprovação humana.
5. O que ninguém soube responder vai em "Dúvidas em aberto", não inventado.
6. Coloque na pasta da atribuição e rode `foton ingerir /conhecimento`; confira com
   `foton buscar "<pergunta típica>" --atribuicao <atribuicao>`.

## Nunca no documento

Senhas, tokens, números completos de conta ou cartão, CPF, dados pessoais sensíveis.
Listas de cadastro (fornecedores, usinas com CNPJ e contas) ficam em planilha própria; a rotina só aponta para ela.

## Revisão

Para revisar um rascunho, use o agente `revisor-de-rotinas`.
