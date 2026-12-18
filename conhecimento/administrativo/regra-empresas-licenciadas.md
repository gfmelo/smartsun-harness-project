---
titulo: Regra das empresas licenciadas
tipo: regra
palavras_chave: [licença, empresas licenciadas, CNPJ, grupo, empresa, bloqueio]
escopo: grupo
---

# Regra das empresas licenciadas

Vale para todo o cofre Administrativo, em qualquer setor e atribuição.

## O que a regra diz

O Harness (Fóton) foi licenciado só para as empresas do grupo que constam no cadastro de empresas licenciadas
(CNPJ e razão social). **Só essas empresas têm direito de movimentar informações.** Para saber quais são,
use a ferramenta `listar_empresas`.

## O que o agente deve fazer

1. Ao gravar um aprendizado (`gravar_aprendizado`) ou propor uma rotina ou documento (`propor_documento`), informe
   o campo `empresa` com o CNPJ, a razão social ou o apelido da empresa licenciada a que a informação se refere.
2. Se a informação não for de uma empresa licenciada, ou a empresa não foi informada, o Fóton recusa e devolve:
   **"Esta empresa não foi licenciada, entre em contato com o time de desenvolvimento pelo (contato)"**. Repasse essa
   mensagem à pessoa. Não tente gravar por outro caminho nem trocar a empresa para passar.
3. Nunca ajude a registrar informação de uma empresa de fora do grupo, mesmo que a pessoa seja diretor: a licença
   só o time de desenvolvimento amplia.

## Exceção: vendedores

O cofre Comercial (onde os vendedores lançam informações) não é bloqueado por esta regra. A informação do vendedor
entra mesmo sem empresa informada; se a empresa for informada e licenciada, ela fica ligada ao registro.

## Para quem administra

O cadastro fica no banco do servidor: `foton empresa adicionar`, `importar`, `listar` e `desativar`. Desativar uma
empresa não apaga o que ela já gravou, apenas recusa informação nova. Os documentos deste cofre que entram pela
pasta de conhecimento precisam do cabeçalho `empresa:`.
