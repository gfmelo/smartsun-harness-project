# Login OAuth dos bots e agentes

Os bots não usam mais token fixo: eles entram com o **login de uma pessoa** do
portal, como no Brainiac. O bot passa a ter exatamente o acesso dessa pessoa,
no momento de cada chamada:

- **lê** todos os cofres liberados para ela;
- **grava aprendizados** só nas atribuições dela (ex.: `administrativo/financeiro/contas-a-pagar`);
- se a pessoa for desativada, ou a conexão revogada, o bot perde o acesso na hora.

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

Nenhum cliente se registra sozinho (`FOTON_OAUTH_REGISTRO_ABERTO=false`). O admin
cadastra cada aplicativo com a URI de retorno **exata**:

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
claude mcp add-json --scope user foton '{"type":"http","url":"http://localhost:8000/mcp","oauth":{"clientId":"foton-claude-code","callbackPort":8767}}'
```

Depois, numa sessão nova: `/mcp` → `foton` → **Authenticate**, e chame a ferramenta `identidade`.

### Open Bot, Grok Bot e outros

Precisam suportar OAuth em servidor MCP remoto (Authorization Code + PKCE). Cadastre um
cliente com o `client_id` e a URI de retorno que o bot usar. Se o bot não suportar OAuth,
use o modo legado `FOTON_TOKENS` no `.env` (token fixo, acesso definido ali).

## Conexões e auditoria

Cada consentimento vira uma **conexão** revogável:

```bash
foton conexao listar [email]
foton conexao revogar <id>
foton auditoria
```

No portal, cada pessoa vê e revoga as próprias conexões; o admin vê todas.
