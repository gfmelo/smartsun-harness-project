---
id: decisoes
titulo: Decisões de arquitetura (ADRs)
tipo: indice
status: publicado
versao_foton: "0.4"
atualizado_em: "2026-12-13"
fontes: []
relacionados: [indice, lacunas-e-pendencias]
tags: [adr, decisoes]
---

# Decisões de arquitetura (ADRs)

Uma decisão por arquivo, numerada. Decisão que mudar não é apagada: o ADR antigo fica com `status: substituida` e aponta para o novo.

| ADR | Decisão | Status |
|---|---|---|
| [0001](0001-python-mcp-sqlite-embeddings-locais.md) | Python, SDK MCP oficial, SQLite e embeddings locais | aceita |
| [0002](0002-sqlite-wal-processo-unico.md) | SQLite com WAL num processo único para 15+ bots | aceita |
| [0003](0003-hierarquia-cofre-setor-atribuicao.md) | Hierarquia cofre > setor > atribuição | aceita |
| [0004](0004-oauth-pkce-login-da-pessoa.md) | Bots entram por OAuth com PKCE e o login da pessoa | aceita |
| [0005](0005-ler-cofre-inteiro-gravar-na-atribuicao.md) | Agente lê o cofre inteiro e grava só na atribuição do usuário | aceita |
| [0006](0006-aprendizados-como-proposta.md) | Aprendizados dos bots entram como proposta com revisão humana | aceita |
| [0007](0007-portal-no-mesmo-processo.md) | Portal web no mesmo processo, sem framework de frontend | aceita |
| [0008](0008-validacao-local-antes-da-vps.md) | Validar na WSL antes da VPS HostGator (WSL como cópia da VPS desde a v0.4) | aceita |
| [0009](0009-registro-com-aprovacao-do-admin.md) | Registro de aplicativos com aprovação do admin | aceita |
| [0010](0010-catalogo-de-bots-e-mcp-so-para-bots.md) | Catálogo de bots no Fóton e MCP só para bots cadastrados | aceita |
| [0011](0011-credenciais-ficam-no-cofre-do-cliente.md) | Credenciais ficam no cofre do cliente; o Fóton só declara | aceita |
| [0012](0012-submissao-de-bots-por-bots.md) | Bots submetem bots ao portal, sempre com aprovação humana | aceita |
| [0013](0013-permissoes-por-area.md) | Permissões por área no cadastro do usuário; criar bot só com permissão | aceita |
| [0014](0014-empresas-licenciadas.md) | Só empresas licenciadas movimentam informações; vendedores nunca bloqueados | aceita |

Para registrar uma decisão nova, copie um ADR existente, use o próximo número e adicione a linha acima.
