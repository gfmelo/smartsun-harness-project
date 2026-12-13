# Portal web do Fóton

Interface para pessoas, no mesmo processo do servidor MCP. Estrutura inspirada no
Brainiac (login, escolha de cofre, abas Mapa, Skills, Agentes e Docs) com a
identidade visual do Fóton.

| Endereço | Quem usa | Credencial |
| --- | --- | --- |
| `/mcp` | bots | `Authorization: Bearer <token do bot>` |
| `/`, `/portal/*`, `/api/v1/*` | pessoas | cookie de sessão (e-mail e senha) |
| `/saude` | monitoramento | nenhuma |

Uma credencial não abre a outra área: o token de bot não entra no portal e o
cookie do portal não entra no MCP.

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
| `GET /busca?q=&cofre=` | a mesma busca híbrida dos bots |
| `GET /skill?cofre=` | SKILL.md do cofre, gerada com os setores atuais |

## Estrutura declarada

`FOTON_ESTRUTURA` aponta para um YAML com cofres, setores e atribuições
(modelo em `deploy/estrutura.exemplo.yaml`). O mapa mostra esses nós mesmo antes
de existirem documentos, e os nomes de exibição (com acento) vêm daí. A
estrutura real da empresa fica na VPS, fora deste repositório público.

## Segurança

- Senhas com scrypt e sal aleatório. O banco guarda só o sha256 do cookie.
- 5 tentativas erradas por e-mail ou IP em 15 minutos bloqueiam novas tentativas.
- Login só aceita JSON. CSP sem scripts de terceiros, `frame-ancestors 'none'`.
- Atrás do Caddy (HTTPS). Com `FOTON_COOKIE_SEGURO=true`, o cookie só trafega por HTTPS.

## Suposições a confirmar

1. Contas criadas pelo administrador na VPS. Sem cadastro aberto e sem login Google/Microsoft.
2. Nomes dos agentes (Lúmen, Prisma, Zênite) são sugestões; a aba Agentes ainda é só vitrine.
3. Aba Custos: o servidor ainda não mede uso por bot.
4. Skills por atribuição: ainda não há catálogo; a skill do cofre cobre todas.
5. Aprovar e rejeitar aprendizados continua pela CLI; o portal só mostra os pendentes.
