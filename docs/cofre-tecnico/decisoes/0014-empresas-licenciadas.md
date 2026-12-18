---
id: adr-0014
titulo: "ADR 0014: Só empresas licenciadas movimentam informações; vendedores nunca são bloqueados"
tipo: adr
status: aceita
versao_foton: "0.10"
atualizado_em: "2026-12-18"
fontes: [src/foton/empresas.py, src/foton/base.py, src/foton/servidor.py, src/foton/ingestao.py, src/foton/cli.py]
relacionados: [decisoes, modelo-de-dados, ferramentas-mcp, seguranca, adr-0005]
tags: [adr, licenca, empresas, seguranca]
---

# ADR 0014: Empresas licenciadas

## Contexto

A SmartSun é um grupo de empresas e o Fóton foi licenciado só para elas. O Glaucio pediu (18/dez/2026) um cadastro
de empresas e uma recusa para informação que não seja de uma delas, para que nenhum diretor use o Harness com
uma empresa fora do escopo. Pediu também cuidado para não bloquear a entrada de informações dos vendedores.

## Decisão

- Tabela `empresas` (CNPJ com dígito verificador conferido, razão social, apelido, ativa). Os dados reais ficam só
  no banco da VPS (`foton empresa importar`); o repositório é público e não os tem.
- `Base.resolver_empresa` é o ponto único da regra, chamado pela ingestão (cabeçalho `empresa:`) e pelas
  ferramentas `gravar_aprendizado` e `propor_documento` (campo `empresa`). A empresa é guardada em `documentos.empresa`.
- Com pelo menos uma empresa cadastrada, informação sem empresa ou de empresa fora do cadastro (ou desativada) é
  recusada com: "Esta empresa não foi licenciada, entre em contato com o time de desenvolvimento pelo <contato>".
  O contato vem de `FOTON_LICENCA_CONTATO` (não vai para o Git).
- **Vendedores:** `FOTON_EMPRESAS_ISENTOS` (padrão `comercial`) lista cofres/setores que a regra nunca bloqueia.
  Se a empresa for informada e licenciada, fica ligada; senão o documento entra sem empresa (o cliente do vendedor
  não é empresa licenciada, então não pode ser motivo de recusa).
- Arquivo da pasta de conhecimento com `escopo: grupo` no cabeçalho é regra do grupo todo e não precisa de empresa
  (é o caso da própria regra, na raiz do Administrativo). Agentes não conseguem usar isso.
- Cadastro vazio = regra desligada, para bancos existentes continuarem funcionando até a primeira empresa entrar.
- Desativar uma empresa não apaga os documentos dela; só recusa os novos.

## Consequências

- Ao ligar a regra na VPS, documentos do Administrativo na pasta de conhecimento precisam do cabeçalho `empresa:`
  para serem reindexados (os já indexados ficam como estão). Sem isso, `foton ingerir` lista o erro com a mensagem.
- Brecha conhecida: quem tem acesso ao cofre isento (comercial) grava lá sem empresa. Quem decide ampliar ou
  esvaziar a lista de isentos é o administrador, via `FOTON_EMPRESAS_ISENTOS`.
- A regra vale para o que passa pelo Fóton (MCP e ingestão). Não impede alguém de usar a mesma conta de outra forma fora dele.
- Pendente: tela de empresas no portal (hoje só CLI) e filtro por empresa na busca.

## Alternativas

- Empresa padrão quando não informada: deixaria de recusar informação "solta" e abriria a brecha que se quer fechar.
- Bloquear também o comercial: bloquearia os vendedores, o que o Glaucio pediu para evitar.
