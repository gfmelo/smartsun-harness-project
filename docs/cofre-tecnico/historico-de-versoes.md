---
id: historico-de-versoes
titulo: Histórico de versões
tipo: referencia
status: publicado
versao_foton: "0.10.0"
atualizado_em: "2026-12-18"
fontes: [pyproject.toml, src/foton/__init__.py]
relacionados: [indice, lacunas-e-pendencias]
tags: [versoes, changelog]
---

# Histórico de versões

Versões lógicas do projeto. Desde a v0.4 o número do pacote (`pyproject.toml` e `__init__.py`)
acompanha a versão lógica.

## v0.10.0 (18/dez/2026): empresas licenciadas

- Cadastro de empresas licenciadas (tabela `empresas`, CLI `foton empresa adicionar|importar|listar|desativar`,
  ferramenta MCP `listar_empresas`). Só elas movimentam informações: documentos, aprendizados e rotinas trazem a
  empresa (coluna `documentos.empresa`, cabeçalho `empresa:` na ingestão, campo `empresa` nas ferramentas).
- Empresa fora do cadastro (ou ausente) é recusada com "Esta empresa não foi licenciada, entre em contato com o time
  de desenvolvimento pelo <contato>". Cofre `comercial` (vendedores) nunca é bloqueado. Cadastro vazio = regra desligada.
- Regra anexada na raiz do Administrativo (`conhecimento/administrativo/regra-empresas-licenciadas.md`).
  Ver [ADR 0014](decisoes/0014-empresas-licenciadas.md). Migra o banco (tabela e coluna novas, sem perder dados).

## v0.9.0 (16/dez/2026): permissões por área e "agentes" no portal

- **Correção de segurança:** membro criava bots (a rota só exigia login). Agora criar bot exige a permissão
  `bots_criar`, que o padrão de membro não tem; vale no portal e no `submeter_bot` do MCP.
- Uma flag por área no cadastro do usuário (coluna `usuarios.permissoes`), editável em Usuários e acessos e
  pela CLI (`foton usuario editar --permissoes`, `foton usuario permissoes`). Ver [Acesso e permissões](acesso-e-permissoes.md).
- Revisão, usuários, aplicativos, auditoria e skills padrão podem ser delegados sem tornar a pessoa admin, sem escalada.
- Tirar "Conexões OAuth" derruba na hora os tokens OAuth da pessoa no MCP.
- **Bot vira agente em tudo:** portal, rotas `/api/v1/agentes`, URL `/a/<token>` (antes `/b/`), token `ftag_` (antes `ftb_`),
  ferramentas MCP `meu_agente`, `propor_melhoria_agente` e `submeter_agente`, campos da API e tabelas do banco. A aba de
  agentes de exemplo saiu. Ver [ADR 0013](decisoes/0013-permissoes-por-area.md).
- **Quebra as conexões atuais** (aceito pelo Glaucio): todas as URLs de agente precisam ser geradas de novo no portal.
- **Migra o banco** (coluna `permissoes`, tabelas renomeadas, sem perder cadastros): fazer backup antes de subir.

## v0.8.2 (15/dez/2026): revisão de propostas no portal

- Nova tela **Revisão de propostas** no menu da conta (junto de Usuários e acessos), só para administradores: oculta
  para os demais e bloqueada na API (403). Lista as rotinas (`propor_documento`) e os aprendizados pendentes dos bots,
  com texto completo, quem propôs (bot de origem), onde ficam e botões Aprovar e Rejeitar, com motivo opcional.
- Tudo na auditoria: `documento.aprovar` e `documento.rejeitar`, com título, origem, autor, nó e motivo.
- `foton listar --origem rotina` passa a funcionar.
- Antes só havia `foton aprovar/rejeitar <id>` na linha de comando.
- Não aplicada na VPS até o Glaucio confirmar; a v0.8.1 e a v0.8.2 podem ir juntas.

## v0.8.1 (15/dez/2026): recusas do MCP explicadas

- Achado do teste do OpenBot na HostGator: login OAuth concluído e `POST /mcp` com 401; e erro de "Protected resource
  /mcp does not match expected /b/<token>/mcp" ao usar a URL do bot.
- URL do bot inválida, revogada ou de bot parado responde 404 ou 403 com mensagem clara e sem `WWW-Authenticate`:
  o 401 fazia o cliente tentar um login OAuth que não resolve e escondia o motivo.
- Todo acesso recusado no MCP registra na auditoria o motivo (`mcp.recusado`: aplicativo sem bot ativo vinculado,
  token revogado, vencido, usuário ou aplicativo desativado), no máximo 1 vez por minuto por motivo e alvo; nunca grava o token.
- Conexão OAuth de aplicativo vinculado a bot ativo recebe leitura e proposta (como a URL do bot); o "Onde grava" do
  cadastro continua limitando o que grava, sempre pendente.
- `foton diagnostico` lista os aplicativos OAuth e o bot de cada um, com ATENÇÃO quando falta um bot ativo.
- Não aplicada na VPS até o Glaucio confirmar.

## v0.8.0 (15/dez/2026): gravação clara e documentos propostos por bots

- Achado do teste real do bot Foton IA: a gravação foi recusada por falta de lugar de gravação (a mensagem vinha com a
  lista vazia) e a tarefa foi parar, aprovada sozinha, na definição do próprio bot em vez do cofre.
- Recusa de gravação didática: diz que falta o lugar de gravação e onde corrigir (Bots > Editar cadastro > Onde grava
  aprendizados), ou em que lugares o bot pode gravar.
- Ferramenta `propor_documento` (rotina ou documento novo, origem `rotina`, pendente de revisão).
- "Onde grava aprendizados" passa a oferecer o **setor inteiro** (cofre > setor, vale para a raiz e todas as
  atribuições), só a quem já pode gravar no setor todo; o servidor confere de novo ao salvar.
- Bot admin só aprova sozinho mudanças de `instrucoes`, `regras` e `observacoes`; skills, credenciais, autonomia e
  modelo esperam uma pessoa. A resposta avisa que mudou a definição do bot, não a base.
- Instruções do MCP, AGENTS.md e descrições das ferramentas dizem qual ferramenta usar em cada caso.
- Limite diário de aprendizados passa a contar também as rotinas propostas.
- Não aplicada na VPS até o Glaucio confirmar. O papel de gestor de setor ficou para uma versão própria.

## v0.7.0 (14/dez/2026): conexão clara, submissão de bots e ajuda didática

- Resultado do primeiro teste real com o OpenBot: o cliente abriu a URL como página, sem MCP, e não tinha como
  propor melhorias nem cadastrar bots. O manifesto agora começa com `leia_primeiro` e traz `como_conectar` (dois
  caminhos: URL do bot, ou login da pessoa com aviso de que o e-mail e a senha do Fóton são pedidos na
  autenticação do MCP), `se_algo_der_errado`, `como_criar_bots`, `permissoes_recomendadas` e `skills_padrao`.
- Ferramenta MCP `submeter_bot`: cadastro `aguardando` aprovação (portal: Aprovar e gerar URL, Recusar); aprovado
  na hora só para bot admin com pessoa admin. Erros de ferramentas voltam como `ok=false` com o que fazer e um
  exemplo ([ADR 0012](decisoes/0012-submissao-de-bots-por-bots.md)).
- Credenciais por serviço, tipo e quantidade (inclusive `variavel`), sem nome de item: o cofre do OpenBot não
  guarda nome personalizado. A regra manda conferir por site e usuário.
- Skill padrão `criar-bot` (entrevista de 8 perguntas, uma por vez) em todo bot; o admin ajusta o texto no portal.
- Sem mudança destrutiva de esquema (tabela nova `skills_padrao`; `bots.situacao` ganha `aguardando`).
- Não aplicada na VPS KingHost até o Glaucio confirmar.

## v0.6.0 (14/dez/2026): credenciais necessárias

- Seção "Credenciais necessárias" na definição do bot (sem valor), no manifesto, no `AGENTS.md`, em
  `meu_bot` e no portal, com a regra: pedir antes de operar e guardar só no cofre do cliente.
- `segredos.py`: o servidor recusa texto com cara de segredo em definição, propostas, aprendizados e
  documentos ingeridos. Sem mudança de esquema do banco. [ADR 0011](decisoes/0011-credenciais-ficam-no-cofre-do-cliente.md).
- Não aplicada na VPS KingHost (continua na v0.5.0).

## v0.5.0 (em desenvolvimento, 14/dez/2026): catálogo de bots

- Aba **Bots** no portal: cadastro com seletor de nós (cofre, setor, atribuição, documento), URL do bot
  (`/b/<token>`), versões com reversão, propostas de melhoria com aprovação do admin (automática para bot `admin`).
- URL do bot: manifesto com ETag/304, pacote por cliente (formato do OpenBot e do GrokBot ainda suposto),
  estado, propostas e MCP em `/b/<token>/mcp`.
- `FOTON_MCP_ACESSO=bots` (padrão): só bots cadastrados usam o MCP. Ferramentas novas `meu_bot`,
  `propor_melhoria_bot` e `avisar_memoria_local`. Regra de ouro da memória em todo bot.
- Ao atualizar: conexões OAuth sem bot vinculado e `FOTON_TOKENS` param de acessar o MCP ([ADR 0010](decisoes/0010-catalogo-de-bots-e-mcp-so-para-bots.md)).

## v0.4.0 (13/dez/2026): preparação do deploy na HostGator

- Registro dinâmico de aplicativos com aprovação do admin: `FOTON_OAUTH_REGISTRO=fechado|aprovacao|aberto`
  (padrão `fechado`; VPS e WSL usam `aprovacao`), botões Aprovar/Recusar no portal, `foton cliente aprovar`.
- Limpeza automática do banco (tokens OAuth vencidos ou revogados, pedidos, sessões, apps não aprovados,
  auditoria antiga) e `foton limpar`; `foton diagnostico` para comparar WSL e VPS.
- Imagem com versão fixa (`python:3.12.16-slim-bookworm`, `caddy:2.11.9`) e dependências travadas com
  hash (`deploy/requirements.lock`); Caddy sempre ligado, também na WSL (`https://localhost`).
- Backup sem `.env`, com `integrity_check` e `.sha256`; `deploy/restaurar.sh`; `deploy/instalar-rotinas.sh` (cron).
- Modelo de embeddings usa o cache primeiro; `FOTON_MODELO_OFFLINE`. DEPLOY.md sem tokens fixos para os bots (`0f06d01`).
- Ajustes da validação com o OpenBot real: página "Aplicativo aguardando aprovação" (`3ee8c91`); re-registro
  do mesmo aplicativo reaproveita o cliente aprovado e `/health` vira apelido de `/saude` (`c4af87d`).

## v0.3 (13/dez/2026): portal e OAuth

- Portal web: login de pessoas (scrypt, cookie), escolha de cofre, abas Mapa, Skills, Agentes e Docs,
  busca, SKILL.md gerada por cofre (`d0abe83`).
- Mapa com física estilo Obsidian (`50bda8f`).
- Login dos bots por OAuth 2.1 com PKCE e consentimento; papéis admin/membro; acesso por
  cofre/setor/atribuição; conexões revogáveis; auditoria (`48804e7`, `2d7c602`).
- Menu "Conta ▾", consentimento no formato do Brainiac, clientes com cadastro admin ou automático,
  `none` anunciado nos métodos de autenticação do token (`f7b3c5a`, `5f6fe27`, `112d524`, `1b2691c`, `a15c700`, `1a59db3`).
- Guias de deploy na VPS e de validação local; backup; setores Financeiro e Fiscal (`fd8cc7d`, `29ce28d`, `1c1596c`).

## v0.2 (13/dez/2026): cofres

- Hierarquia cofre > setor > atribuição, token por bot com lista de cofres, limites de
  120 req/min e 50 aprendizados/dia, uma conexão de leitura e uma de escrita (`bd13eaf`).

## v0.1 (13/dez/2026): esqueleto

- Servidor MCP com RAG: SQLite + sqlite-vec + FTS5, fastembed em CPU, ingestão de md/txt/pdf/docx,
  cabeçalho YAML do modelo de rotina, aprendizados pendentes, Docker + Caddy (`6602e18`).

## Correção de HTTPS por IP no branch 1eamoe (15/dez)
- O branch 1eamoe não tinha o commit e9d21bf (FOTON_TLS=ip, default_sni, perfil shortlived). Sem ele o Caddy emite certificado interno para o IP e o handshake falha. O commit foi trazido para o branch (cherry-pick); a VPS sem domínio precisa de `FOTON_TLS=ip` no `.env`.
