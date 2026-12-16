---
id: catalogo-de-agentes
titulo: Catálogo de agentes (URL do agente, manifesto, propostas)
tipo: referencia
status: publicado
versao_foton: "0.9"
atualizado_em: "2026-12-16"
fontes: [src/foton/catalogo.py, src/foton/base_agentes.py, src/foton/api_agentes.py, src/foton/portal.py, src/foton/oauth.py, src/foton/servidor.py, src/foton/portal_web/app.js]
relacionados: [acesso-e-permissoes, ferramentas-mcp, modelo-de-dados, portal-web, seguranca]
tags: [agentes, catalogo, manifesto, propostas, regra-de-ouro]
---

# Catálogo de agentes

Desde a v0.5 o Fóton é o cadastro oficial dos agentes da SmartSun (decisão do Glaucio,
14/dez/2026, [ADR 0010](decisoes/0010-catalogo-de-bots-e-mcp-so-para-bots.md)). Uma pessoa cadastra
o agente no portal (aba **Agentes**), escolhe o que ele consome do Fóton e recebe uma **URL do agente**.
Ela entrega essa URL ao OpenBot ou ao GrokBot. Pela URL o agente baixa instruções, regras, skills e
o endereço do MCP, e envia propostas de melhoria. Só agentes cadastrados usam o MCP.

## Fluxo

1. **Cadastro** (qualquer pessoa logada): nome, cliente (`openbot`, `grokbot`, `outro`), o que o agente
   consome (seletor de nós: cofre, setor, atribuição ou documento, com busca) e onde grava aprendizados
   (uma atribuição em que a pessoa pode gravar, ou nenhuma). Só admin cria agente do tipo `admin`.
2. **URL**: `https://<host>/a/ftag_<43 caracteres>` (256 bits). Aparece uma vez só; o banco guarda o sha256.
   "Gerar URL nova" derruba a anterior na hora; "Revogar URL" derruba tudo.
3. **Uso diário** (o cliente): `GET /a/<token>` com `If-None-Match`; `304` quando nada mudou. Se mudou,
   `GET /a/<token>/pacote?cliente=...`, aplica, e informa em `POST /a/<token>/estado`.
4. **MCP**: `/a/<token>/mcp` (o token da URL vira `Authorization: Bearer` antes de chegar ao SDK)
   ou `Authorization: Bearer ftag_...` em `/mcp`.
5. **Propostas**: `POST /a/<token>/propostas` ou ferramenta `propor_melhoria_agente`. Admin aprova ou
   rejeita no portal; aprovar com definição publica uma versão nova. Agente `admin` com dono `admin`:
   aprovada na hora (`ator = automatico`, auditado). Pessoa não admin editando no portal também gera proposta.

## O que o agente enxerga

`catalogo.agente_restrito`: o acesso **atual** da pessoa (dono da URL, ou quem autorizou por OAuth um
aplicativo vinculado), limitado ao consumo do cadastro. A seleção vira um filtro SQL
(`base.clausula_selecao`) em `buscar`, `listar` e `estrutura`, e `Agente.pode_ler` em `ler_documento`.
Marcar um nível inclui tudo abaixo, inclusive documentos novos. Grava só na atribuição do cadastro,
e só se a pessoa ainda puder gravar lá. Dono desativado, agente pausado ou arquivado: o agente para.

## Manifesto

`catalogo.montar_manifesto`: `formato`, `agente`, `papel_da_pessoa`, `versao`, `lastUpdate`,
`regra_de_ouro`, `definicao` publicada, `conhecimento` (consumo, gravação e a lista de documentos
com data), `mcp.url`, `endpoints`, `proxima_consulta_segundos` (86400) e `hash`
(sha256 do resto). O hash muda quando muda a definição, o cadastro ou qualquer documento consumido.

## Definição e versões

Definição neutra validada por `catalogo.validar_definicao`: `instrucoes`, `regras`, `skills`
(`nome`, `descricao`, `conteudo`), `autonomia`, `modelo`, `observacoes`. Campos desconhecidos e
valores com cara de segredo (`sk-`, `xai-`, `ghp_`, `ftag_`, `Bearer`, chave privada, chaves com
`token`/`senha`/`api_key` em `modelo`) são recusados. Versões são imutáveis; reverter cria uma versão
nova com o conteúdo antigo.

## Regra de ouro

Decisão do Glaucio (14/dez): toda memória do agente vem do Fóton. O texto (`catalogo.REGRA_DE_OURO`) vai
no manifesto, no `AGENTS.md` de todo pacote, nas instruções do servidor MCP e em `meu_agente`. Quando
alguém pede memória local: se `papel_da_pessoa` é `admin`, o agente pergunta se já quer subir a instrução
(e envia por `propor_melhoria_agente`); senão, alerta que foge do padrão e orienta o portal. Em ambos os
casos registra com `avisar_memoria_local` (auditoria `agente.memoria_local`).

**Limite:** o Fóton só instrui o agente. Impedir que o cliente grave memória local depende de configurar
o cliente. [SUPOSIÇÃO] `papel_da_pessoa` é o da conta por trás da conexão; num agente usado por várias
pessoas, o agente não sabe quem está digitando.

## Credenciais necessárias (v0.6)

Decisão do Glaucio (14/dez): o Fóton **não tem cofre de credenciais**. A definição do agente ganha a lista
`credenciais` (nome, descricao, onde_obter, escopo_minimo, obrigatoria), **sem campo de valor**
(`catalogo.validar_credenciais`; até 30 itens, nomes únicos). A lista vai no manifesto
(`credenciais_necessarias`), no `AGENTS.md` ("Credenciais necessárias"), em `meu_agente` e no portal
(editor na tela de instruções e quadro no detalhe do agente). `REGRA_CREDENCIAIS` manda o agente, antes de
operar: pedir à pessoa cada credencial que falte; guardar só nesta máquina, do jeito que o próprio cliente (OpenBot ou
GrokBot) decidir; nunca repetir o valor no chat, nunca gravar em memória ou arquivo comum e
nunca enviar ao Fóton. Obrigatória faltando: não opera a tarefa que depende dela.

Defesa no servidor (`segredos.py`): `exigir_sem_segredo` recusa texto com chave privada, chaves de API
(`sk-`, `xai-`, `ghp_`, `AKIA`...), token `ftag_`, Bearer, JWT, endereço com `usuário:senha@` e atribuições
do tipo `senha: valor`. Vale para a definição do agente (instruções, regras, skills, credenciais), propostas,
`gravar_aprendizado` e ingestão de documentos (`Base.salvar_documento`; o arquivo vira erro no relatório).
**Limite:** é heurística; não pega uma senha escrita no meio de uma frase. O Fóton também só instrui: se o
cliente não cumprir, nada no Fóton impede. Como guardar é decisão do OpenBot e do GrokBot (Glaucio, 14/dez); o Fóton não depende de formato de cofre.

## Tela de cadastro (v0.6)

Layout aprovado pelo Glaucio, em quatro seções: 1 Identificação (nome, serviço OpenBot ou GrokBot, tipo
comum ou admin), 2 O que consome da memória do Fóton (seletor de nós com busca), 3 Credenciais
necessárias (nome, descrição, obrigatória ou opcional; sem campo de valor) e 4 Observações para o agente
(texto livre em `definicao.observacoes`, mostrado no `AGENTS.md` depois da regra de ouro, que é fixa e
não editável). Botões "Cadastrar e gerar URL" e "Cancelar". Na edição de um agente existente, credenciais e
observações mudam em "Editar instruções" (publicação ou proposta, como o resto da definição).

## Conexão, submissão de agentes e ajuda (v0.7)

O primeiro teste real mostrou que o OpenBot só lia a URL como página. O manifesto passou a ensinar, em linguagem
simples, como conectar o MCP (`como_conectar`: caminho 1 pela URL do agente; caminho 2 pelo login da pessoa, com o
aviso de que o e-mail e a senha do Fóton são pedidos na autenticação do MCP) e traz `se_algo_der_errado` (9 problemas
comuns com a solução de cada um), `permissoes_recomendadas` e `GUIA_DE_AJUDA` (o agente diagnostica e conduz a pessoa
em vez de repetir o erro). Desde a v0.9 a pessoa dona precisa da permissão `agentes_criar` (ver [Acesso e permissões](acesso-e-permissoes.md)); sem ela a ferramenta recusa. A ferramenta `submeter_agente` cria o cadastro `aguardando`; só agente admin com pessoa admin
é aprovado na hora ([ADR 0012](decisoes/0012-submissao-de-bots-por-bots.md)). Recusas voltam como `ok=false` com
`o_que_fazer` e `exemplo_correto`. A skill `criar-agente` (`catalogo.SKILL_CRIAR_AGENTE`) vai em todo manifesto, pacote e
`meu_agente`; o admin ajusta o texto no portal (tabela `skills_padrao`). Credenciais: serviço, tipo e quantidade.
[SUPOSIÇÃO] o OpenBot consegue criar agentes sozinho pelas próprias ferramentas e aceitar MCP por URL sem OAuth.

## Gravação e documentos propostos (v0.8)

Gravar fora do cadastro do agente é recusado com orientação. O lugar de gravação do agente é um nó cofre > setor
(> atribuição): sem atribuição vale o setor inteiro, e a tela só o oferece a quem já grava no setor todo.
`propor_documento` cria rotinas pendentes (pasta `rotinas/`, `origem=rotina`) e conta no mesmo limite diário dos
aprendizados. `propor_melhoria_agente` não serve para documentos: o agente admin só aprova sozinho mudanças de
`instrucoes`, `regras` e `observacoes` (`catalogo.CAMPOS_AUTO_APROVADOS`). `FERRAMENTA_CERTA` ensina qual usar.

## Adaptadores por cliente

`catalogo.RENDERIZADORES`. [SUPOSIÇÃO] OpenBot e GrokBot recebem o mesmo pacote genérico: `AGENTS.md`
(regra de ouro, instruções, regras, autonomia, conhecimento), `skills/<nome>/SKILL.md` e `mcp.json`.
`MEMORIA_LOCAL` diz o que desligar em cada cliente, também como suposição. `neutro` devolve o manifesto.
Trocar o formato de um cliente é mexer só nesse dicionário.

## Lacunas

- Formatos reais do OpenBot e do GrokBot (onde ficam instruções, skills e MCP; se recarregam sozinhos).
- Não há atualizador do lado do cliente: o cliente precisa saber ler a URL, ou um script `foton-sync`.
- O limite de requisições da URL é por IP e em memória (como o resto do Fóton).
