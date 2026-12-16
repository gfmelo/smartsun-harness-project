# Login OAuth dos agentes e agentes

Os agentes não usam mais token fixo: eles entram com o **login de uma pessoa** do
portal, como no Brainiac. O agente passa a ter exatamente o acesso dessa pessoa,
no momento de cada chamada:

- **lê** todos os cofres liberados para ela;
- **grava aprendizados** só nas atribuições dela (ex.: `administrativo/financeiro/contas-a-pagar`);
- se a pessoa for desativada, ou a conexão revogada, o agente perde o acesso na hora.

## Fluxo

1. O cliente MCP (Claude Code, Claude.ai, Open Bot...) abre `/authorize` no navegador
   (OAuth 2.1, Authorization Code + PKCE S256, cliente público sem segredo).
2. O Fóton mostra `/portal/autorizar`: login com e-mail e senha e a tela de
   consentimento (Permitir / Negar).
3. O cliente troca o código em `/token` e recebe:
   - **access token** de 10 minutos (`FOTON_OAUTH_ACCESS_SEGUNDOS`);
   - **refresh token** de 30 dias com rotação: cada uso gera um novo e invalida o anterior
     (`FOTON_OAUTH_REFRESH_DIAS`).
4. O cliente usa `Authorization: Bearer <access>` em `/mcp` e renova sozinho.

Endpoints (servidos pelo SDK do MCP): `/authorize`, `/token`, `/revoke`,
`/.well-known/oauth-authorization-server`, `/.well-known/oauth-protected-resource/mcp`.
Sem token, `/mcp` responde 401 com o endereço dos metadados, e o cliente inicia o login sozinho.

## Escopos

| Escopo | Permite |
|---|---|
| `conhecimento:ler` | buscar, ler, listar, ver estrutura e identidade (obrigatório) |
| `conhecimento:propor` | gravar aprendizados (como pendentes) nas atribuições da pessoa |

## Clientes cadastrados

`FOTON_OAUTH_REGISTRO` decide se um aplicativo pode se registrar sozinho (RFC 7591):

| Valor | O que acontece | Onde usar |
|---|---|---|
| `fechado` (padrão do código) | `/register` não existe; só o admin cadastra | quando todos os aplicativos aceitam `client_id` fixo |
| `aprovacao` | o aplicativo se registra, mas fica **aguardando aprovação**; até o admin aprovar, `/authorize` leva a uma página do Fóton "Aplicativo aguardando aprovação" | VPS e WSL (o OpenBot só conecta assim) |
| `aberto` | registrou, já pode pedir login | nunca na VPS; só teste rápido |

O nome antigo `FOTON_OAUTH_REGISTRO_ABERTO=true` ainda vale como `aberto` quando
`FOTON_OAUTH_REGISTRO` não está no `.env`.

Aprovar: no portal, **Conta ▾ > Usuários e acessos > Aplicativos autorizados**, botão
**Aprovar** (confira as URIs de retorno) ou **Recusar** (apaga o pedido). Pela CLI:
`foton cliente listar` e `foton cliente aprovar <client_id>`. No máximo 20 aplicativos
ficam aguardando ao mesmo tempo; os não aprovados em 7 dias somem na limpeza automática.
Depois de aprovar, a pessoa só precisa clicar em conectar de novo no aplicativo. Aplicativos
que se registram de novo a cada login (o OpenBot faz isso) recebem o mesmo `client_id` enquanto
o nome e as URIs de retorno forem os mesmos (`localhost` e `127.0.0.1` contam como iguais), então
a aprovação continua valendo. Mudou a porta de retorno, vira um aplicativo novo para aprovar.

Aplicativos com `client_id` fixo o admin cadastra direto, com a URI de retorno **exata**:

```bash
foton cliente criar foton-claude-code --nome "Claude Code" --redirect http://localhost:8767/callback
foton cliente criar foton-claude-ai --nome "Claude.ai" \
  --redirect https://claude.ai/api/mcp/auth_callback --redirect https://claude.com/api/mcp/auth_callback
foton cliente listar
foton cliente desativar foton-claude-ai     # revoga todas as conexões desse cliente
```

Claude.ai só funciona com o Fóton publicado em HTTPS (VPS com domínio).

### Claude Code

```bash
claude mcp add-json --scope user foton '{"type":"http","url":"https://<FOTON_DOMINIO>/mcp","oauth":{"clientId":"foton-claude-code","callbackPort":8767}}'
```

Depois, numa sessão nova: `/mcp` → `foton` → **Authenticate**, e chame a ferramenta `identidade`.

### Open Bot, Grok Bot e outros

Precisam suportar OAuth em servidor MCP remoto (Authorization Code + PKCE). O OpenBot se
registra sozinho: com `FOTON_OAUTH_REGISTRO=aprovacao`, conecte uma vez, aprove no portal e
conecte de novo. Se o agente pedir `client_id`, cadastre o cliente com a URI de retorno que ele usar. Se o agente não suportar OAuth,
use o modo legado `FOTON_TOKENS` no `.env` (token fixo, acesso definido ali).

## Conexões e auditoria

Cada consentimento vira uma **conexão** revogável:

```bash
foton conexao listar [email]
foton conexao revogar <id>
foton auditoria
```

No portal, cada pessoa vê e revoga as próprias conexões; o admin vê todas.

## v0.5: MCP só para agentes cadastrados

Com `FOTON_MCP_ACESSO=agentes` (padrão desde a v0.5), um token OAuth só vale em `/mcp` se o aplicativo
(`client_id`) estiver vinculado a um agente ativo no portal (aba Agentes, Editar cadastro, campo
"Aplicativo OAuth vinculado", só admin). O agente então lê o que a pessoa que autorizou lê, limitado
aos nós do cadastro. A alternativa sem OAuth é a URL do agente. Ver
[Catálogo de agentes](cofre-tecnico/catalogo-de-agentes.md).

