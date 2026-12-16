# Portal web do Fóton

Interface para pessoas, no mesmo processo do servidor MCP. Estrutura inspirada no
Brainiac (login, escolha de cofre, abas Mapa, Skills, Docs e Agentes) com a
identidade visual do Fóton.

| Endereço | Quem usa | Credencial |
| --- | --- | --- |
| `/mcp` | agentes | OAuth 2.1 com PKCE, autorizado pela pessoa no navegador |
| `/authorize`, `/token`, `/.well-known/*` | clientes OAuth | servidas pelo MCP, não pelo portal |
| `/portal/autorizar` | pessoas | página de consentimento (cookie de sessão) |
| `/`, `/portal/*`, `/api/v1/*` | pessoas | cookie de sessão (e-mail e senha) |
| `/saude` | monitoramento | nenhuma |

Uma credencial não abre a outra área: o acesso OAuth de um agente não entra no
portal e o cookie do portal não entra no MCP.

## Conectar um agente (OAuth)

1. Um administrador cadastra o aplicativo em **Usuários e acessos > Aplicativos
   autorizados** (client_id, nome e URIs de retorno HTTPS ou localhost) ou com
   `foton cliente`. Se o aplicativo se registra sozinho (OpenBot), ele aparece ali como
   **Aguardando aprovação** e o admin clica em **Aprovar** (`FOTON_OAUTH_REGISTRO=aprovacao`).
   Até lá, quem tenta conectar vê a página "Aplicativo aguardando aprovação". Se o aplicativo se
   registrar de novo (o OpenBot faz isso a cada login), recebe o mesmo cliente já aprovado.
2. No cliente (Claude, Grok Bot, OpenBot…), a pessoa adiciona a URL do MCP.
3. O cliente abre `/authorize`, que leva a `/portal/autorizar?pedido=…`. Sem
   sessão, a página pede e-mail e senha; com sessão, mostra o aplicativo, as
   permissões (`conhecimento:ler`, `conhecimento:propor`) e o acesso da pessoa.
4. **Permitir** devolve o código ao aplicativo; **Negar** devolve `access_denied`.
5. A pessoa vê e revoga as conexões em **Minhas conexões** (botão **Conta ▾**).
   Desativar a conta derruba todas as conexões dela.

## Contas

```sh
foton usuario criar ana@exemplo.com --nome "Ana" --cofres administrativo   # pede a senha (mín. 10)
foton usuario listar
foton usuario desativar ana@exemplo.com                                     # encerra as sessões
```

Sem `--cofres`, a pessoa vê todos os cofres. Criar de novo um e-mail existente
troca a senha e encerra as sessões abertas.

## Rotas da API (`/api/v1`)

| Rota | O que faz |
| --- | --- |
| `POST /sessao` `{email, senha}` | entra; cria cookie HttpOnly, SameSite=Strict, 8 h |
| `DELETE /sessao` | sai; apaga a sessão no servidor |
| `GET /eu` | nome, cofres visíveis e URL do MCP |
| `GET /mapa?cofre=` | setores > atribuições > documentos do cofre (grafo e biblioteca) |
| `GET /documentos/{id}` | documento completo |
| `GET /busca?q=&cofre=` | a mesma busca híbrida dos agentes |
| `GET /skill?cofre=` | SKILL.md do cofre, gerada com os setores atuais |
| `GET /oauth/pedido?pedido=` | dados do pedido de autorização (página de consentimento) |
| `POST /oauth/decidir` `{pedido, aprovar}` | decide e devolve `{redirect}` |
| `GET /conexoes`, `DELETE /conexoes/{id}` | conexões da própria pessoa |

Só administradores (`papel: admin`; o primeiro usuário criado é admin):

| Rota | O que faz |
| --- | --- |
| `GET/POST /admin/usuarios`, `PATCH /admin/usuarios/{email}` | criar, editar, trocar senha, papel, acesso, ativar/desativar |
| `GET /admin/conexoes`, `DELETE /admin/conexoes/{id}` | todas as conexões |
| `GET/POST /admin/clientes`, `POST /admin/clientes/{id}/aprovar`, `POST /admin/clientes/{id}/desativar` | aplicativos OAuth (aprovar quem se registrou sozinho; desativar um aguardando = recusar) |
| `GET /admin/auditoria` | registro de alterações |
| `GET /admin/estrutura` | cofres > setores > atribuições para escolher acessos |

Acesso de cada pessoa: lista de `{cofre, setor?, atribuicao?}` ou `null` (todos
os cofres). Ler vale para o que está marcado; propor aprendizados, só nas
atribuições cobertas. Não é possível remover ou rebaixar o último administrador ativo.

## Estrutura declarada

`FOTON_ESTRUTURA` aponta para um YAML com cofres, setores e atribuições
(modelo em `deploy/estrutura.exemplo.yaml`). O mapa mostra esses nós mesmo antes
de existirem documentos, e os nomes de exibição (com acento) vêm daí. A
estrutura real da empresa fica na VPS, fora deste repositório público.

## Segurança

- Senhas com scrypt e sal aleatório. O banco guarda só o sha256 do cookie.
- 5 tentativas erradas por e-mail ou IP em 15 minutos bloqueiam novas tentativas.
- Login e todas as alterações só aceitam JSON (formulário de outro site não passa). CSP sem scripts de terceiros, `frame-ancestors 'none'`.
- Atrás do Caddy (HTTPS). Com `FOTON_COOKIE_SEGURO=true`, o cookie só trafega por HTTPS.

## Suposições a confirmar

1. Contas criadas por um administrador (portal ou CLI). Sem cadastro aberto e sem login Google/Microsoft.
2. A aba Agentes é o catálogo de agentes (v0.9); a vitrine Lúmen, Prisma e Zênite e a aba Custos saíram.
3. Cada área do portal depende das permissões do usuário (v0.9): ver docs/cofre-tecnico/acesso-e-permissoes.md.
4. Skills por atribuição: ainda não há catálogo; a skill do cofre cobre todas.
5. Aprovar e rejeitar aprendizados continua pela CLI; o portal só mostra os pendentes.
