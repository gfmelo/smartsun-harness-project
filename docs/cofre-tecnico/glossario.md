---
id: glossario
titulo: Glossário
tipo: glossario
status: publicado
versao_foton: "0.5"
atualizado_em: "2026-12-14"
fontes: []
relacionados: [indice, acesso-e-permissoes]
tags: [glossario]
---

# Glossário

| Termo | Significado |
|---|---|
| **Fóton** | Nome do produto: a base de conhecimento dos agentes da SmartSun. Tagline "Energia que pensa." |
| **Harness** | O conjunto servidor MCP + base de conhecimento + agentes que a proposta comercial contratou |
| **MCP** | Model Context Protocol: protocolo pelo qual os agentes chamam as ferramentas do Fóton |
| **RAG** | Retrieval-Augmented Generation: o agente busca trechos na base antes de responder |
| **Agente / agente** | Qualquer cliente MCP que usa o Fóton (Claude, Grok Bot, Open Bot...) |
| **Cofre** | Primeiro nível do conhecimento (Administrativo, Comercial, Diretoria). Equivale ao cofre do Brainiac |
| **Setor** | Segundo nível, dentro do cofre (Financeiro, Fiscal). Equivale à squad do Brainiac |
| **Atribuição** | Terceiro nível, ligado ao setor (ex.: Contas a pagar). Equivale ao produto do Brainiac |
| **Rotina** | Documento escrito pela equipe no modelo de rotina (cabeçalho YAML + 12 seções) |
| **Documento** | Registro da base com `origem=documento`: veio de um arquivo ingerido |
| **Aprendizado** | Registro com `origem=aprendizado`: gravado por um agente, entra como `pendente` |
| **Pendente / aprovado / rejeitado** | Status de revisão. Rejeitado some da busca |
| **Trecho** | Pedaço de um documento (até 1200 caracteres) com a seção de onde veio |
| **Busca híbrida** | Junção da busca por significado (vetores) com a busca por palavras (FTS5) via RRF |
| **RRF** | Reciprocal Rank Fusion: soma `1/(60 + posição)` de cada ranking |
| **Embedding** | Vetor de 384 números que representa o significado de um texto |
| **Ingestão** | `foton ingerir`: ler arquivos, dividir em trechos, calcular vetores e gravar |
| **Estrutura declarada** | YAML (`FOTON_ESTRUTURA`) com cofres, setores, atribuições e nomes de exibição |
| **Conexão** | Um consentimento OAuth de uma pessoa para um aplicativo; revogável |
| **Cliente OAuth** | Aplicativo cadastrado (`client_id` + URIs de retorno) que pode pedir login |
| **PKCE** | Proof Key for Code Exchange: prova que quem troca o código é quem pediu |
| **Escopo** | Permissão do token: `conhecimento:ler`, `conhecimento:propor` |
| **Modo legado** | Token fixo em `FOTON_TOKENS`, para agentes sem OAuth (desde a v0.5 só com `FOTON_MCP_ACESSO=aberto`) |
| **Agente cadastrado** | Agente registrado no portal, com URL própria, consumo escolhido e definição versionada ([Catálogo de agentes](catalogo-de-agentes.md)) |
| **URL do agente** | `/a/<token>`: endereço secreto que o agente usa para baixar o manifesto, enviar propostas e falar com o MCP |
| **Credenciais necessárias** | Lista (sem valores) do que o agente precisa para operar; o valor fica no cofre do cliente |
| **Regra de ouro** | Toda memória do agente vem do Fóton; o agente não grava memória local e orienta a subir no portal |
| **Portal** | Interface web das pessoas (mapa, skills, agentes, docs, administração) |
| **Brainiac** | Base de conhecimento da Softcom usada como referência de estrutura e de login |
| **WSL `harness-vps`** | Máquina de validação local (Ubuntu 24.04 no Windows) |
| **Cofre técnico** | Esta pasta: notas de engenharia sobre o código do Fóton |
