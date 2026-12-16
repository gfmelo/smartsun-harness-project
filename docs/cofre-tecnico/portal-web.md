---
id: portal-web
titulo: Portal web
tipo: referencia
status: publicado
versao_foton: "0.9"
atualizado_em: "2026-12-16"
fontes: [src/foton/portal.py, src/foton/permissoes.py, src/foton/portal_web/index.html, src/foton/portal_web/app.js, src/foton/portal_web/app.css, src/foton/portal_web/autorizar.html, src/foton/portal_web/autorizar.js, docs/PORTAL.md, src/foton/portal_web/app.js]
relacionados: [fluxo-oauth, acesso-e-permissoes, seguranca]
tags: [portal, interface, api]
---

# Portal web

Interface das pessoas, servida pelo mesmo processo do MCP. Estrutura inspirada no
Brainiac (login, escolha de cofre, abas, busca, seletor de cofre) com a identidade
Fóton. Referência completa de rotas: [docs/PORTAL.md](../PORTAL.md).

## Telas

| Tela | Conteúdo |
|---|---|
| Login | e-mail e senha (sem cadastro aberto) |
| Cofres | cartões dos cofres visíveis; previstos aparecem "em breve" |
| **Mapa** | grafo cofre → setores → atribuições → documentos, com física estilo Obsidian (molas e repulsão), arrastar puxa vizinhos, prévia ao passar o mouse, clique abre o documento no painel; biblioteca em lista |
| **Skills** | "Passos iniciais" (SKILL.md do cofre, gerada por `gerar_skill`) e "Skills das atribuições" (ainda vitrine) |
| **Agentes** | o catálogo de agentes (até a v0.8.2 a aba se chamava Agentes; a vitrine Lúmen/Prisma/Zênite saiu na v0.9) |
| **Docs** | Começar, Autorização, Ferramentas MCP, API e respostas, Padrões de rotina |
| Busca | a mesma busca híbrida dos agentes, limitada aos cofres da pessoa |
| Conta ▾ | cada item aparece conforme as permissões da pessoa (v0.9, ver [Acesso e permissões](acesso-e-permissoes.md)): Agentes, Minhas conexões, Usuários e acessos, Revisão de propostas. Usuários e acessos (pessoas, conexões, aplicativos autorizados com Aprovar/Recusar para quem aguarda, registro de alterações) |
| `/portal/autorizar` | consentimento OAuth no formato do Brainiac: aplicativo, permissões, `client_id`, `redirect_uri`, `resource`, acesso da pessoa, botões Recusar e Autorizar acesso; aviso quando o cliente se registrou sozinho; com `?aguardando=1`, página "Aplicativo aguardando aprovação" (cliente que se registrou e o admin ainda não aprovou) |

O menu era um ícone de engrenagem e virou o botão "Conta ▾" porque o ícone parecia o sol da
marca e ninguém o achava.

## Frontend

HTML, CSS e JavaScript puros em `src/foton/portal_web/`, sem framework e sem build.
A CSP só permite scripts do próprio site; fontes vêm do Google Fonts (`fonts.googleapis.com`
e `fonts.gstatic.com`). O mapa é desenhado em JavaScript próprio (sem biblioteca de grafo).

## Permissões e nomes (v0.9)

Cada rota usa `exige(<permissão>)` em `portal.py` (o `so_admin` saiu). O `app.js` lê `eu.permissoes` e esconde o que
tiver `data-perm` sem permissão; a rota da tela também redireciona. O formulário de usuário tem caixinhas de
permissão (`GET /api/v1/admin/permissoes`). Desde a v0.9 tudo o que era "bot" se chama "agente", também nas rotas
(`/api/v1/agentes`), no hash da tela (`#agentes`) e nos campos da API.

## Revisão de propostas (v0.8.2)

Item do menu da conta (`#revisao`), para quem tem a permissão `revisao` (v0.9; antes só administradores), que só vê e decide o que está no seu `acesso` de gravação. `GET /api/v1/revisao` lista os documentos
pendentes que não são `documento` (rotinas e aprendizados); `POST /api/v1/revisao/{id}/decidir` com `aprovar`
(verdadeiro ou falso) e `motivo` opcional aprova ou rejeita (409 se não está pendente; 403 para quem não é admin). O
texto completo vem de `GET /api/v1/documentos/{id}`.

## Aba Agentes (v0.5)

Lista de agentes (o admin vê todos), cadastro com seletor de nós (árvore cofre > setor > atribuição >
documento, com busca; marcar um nível inclui os de baixo), detalhe (URL, consumo, regra de ouro,
instruções, propostas, histórico com reversão, pré-visualização do pacote por cliente) e fila de
propostas com aprovar e rejeitar (admin). A URL completa aparece só ao ser gerada. Rotas em
`/api/v1/agentes`, `/api/v1/nos` e `/api/v1/propostas`; detalhes em [Catálogo de agentes](catalogo-de-agentes.md).

## API

Prefixo `/api/v1`, só JSON. Rotas de pessoas exigem cookie (`protegido`); rotas `/admin/*`
exigem papel admin (`so_admin`). Escritas só aceitam `Content-Type: application/json`.

## Identidade visual

Âmbar `#FFB21A`, Ink `#0E1117` (fundo), Sinapse `#3FD0C9` (turquesa), Névoa `#F7F4EC`,
Grafite `#171C26`, Fumaça `#98A2B3`. Fontes: Space Grotesk (títulos), Inter (texto),
JetBrains Mono (dados). Marca: sol âmbar com nós turquesa; tagline "Energia que pensa."

## Como mudar o portal

1. Rota nova: função em `criar_portal`, envolvida em `protegido` ou `so_admin`, e entrada na
   lista `rotas`. Rotas novas fora de `/api/v1/` e `/portal/` precisam entrar em `PREFIXOS_PORTAL`.
2. Teste em `tests/test_portal.py` (inclua o caso sem login e o caso membro x admin).
3. Atualize `docs/PORTAL.md` e esta nota. Tire um print para o Glaucio validar.

## Lacunas

- Aprovar e rejeitar aprendizados só pela CLI; o portal apenas mostra os pendentes.
- Skills das atribuições ainda é vitrine.
- `docs/PORTAL.md` ainda fala em "menu da engrenagem" (hoje é "Conta ▾").
