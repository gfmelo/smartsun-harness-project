---
id: seguranca
titulo: Segurança
tipo: referencia
status: publicado
versao_foton: "0.4"
atualizado_em: "2026-12-13"
fontes: [deploy/restaurar.sh, src/foton/portal.py, src/foton/oauth.py, src/foton/auth.py, src/foton/base.py, src/foton/servidor.py, .gitignore, deploy/backup.sh, deploy/Caddyfile]
relacionados: [fluxo-oauth, acesso-e-permissoes, operacao-e-deploy, lacunas-e-pendencias]
tags: [seguranca, oauth, sessao, segredos]
---

# Segurança

## Regras do projeto

- O repositório `gfmelo/smartsun-harness-project` é **público**. Nunca vão para o Git:
  rotinas e documentos reais da SmartSun, `estrutura.yaml` real, `.env`, tokens, senhas,
  e-mails reais, IP e porta da VPS, dados bancários. O `.gitignore` bloqueia `.env`, `dados/`
  e tudo em `conhecimento/` exceto os `_LEIA-ME.md`.
- Senhas só são digitadas no terminal da VM ou da VPS, nunca em chat ou e-mail.
- Nada de pagamento, baixa ou transmissão fiscal feito por bot sem aprovação humana
  (princípio do levantamento financeiro). O Fóton hoje só lê e propõe.

## Controles existentes

| Área | Controle |
|---|---|
| Senhas | scrypt (n=2^14, r=8, p=1), sal de 16 bytes, comparação em tempo constante; mínimo de 10 caracteres; hash falso quando o e-mail não existe (mesmo tempo de resposta) |
| Login | 5 falhas por e-mail ou por IP em 15 minutos bloqueiam (429) |
| Sessão | cookie aleatório `foton_sessao`, HttpOnly, SameSite=Strict, Secure (exceto localhost ou `FOTON_COOKIE_SEGURO=false`), 8 h; banco guarda só o sha256; sair apaga no servidor; desativar ou trocar senha apaga todas |
| CSRF | escritas do portal só aceitam JSON; SameSite=Strict |
| Cabeçalhos | CSP sem scripts de terceiros, `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: same-origin` |
| OAuth | PKCE S256 obrigatório, clientes cadastrados, `redirect_uri` exato, código de uso único (5 min), access de 10 min, refresh com rotação, tokens guardados como sha256, revogação por conexão, cliente ou usuário |
| Bots | escopo de leitura e de proposta separados; gravação limitada às atribuições; 120 req/min; 50 aprendizados/dia; aprendizados entram como pendentes |
| Separação | cookie não vale em `/mcp`; Bearer não vale no portal |
| DNS rebinding | `FOTON_HOSTS_PERMITIDOS` ativa a checagem de Host e Origin no MCP |
| Rede | porta 8000 só em 127.0.0.1; HTTPS pelo Caddy (Let's Encrypt) |
| Auditoria | tabela `auditoria`: usuários, clientes, conexões, autorizações e negativas |
| Token legado | comparação em tempo constante percorrendo todos os tokens |

## Riscos conhecidos

| Risco | Situação |
|---|---|
| Bloqueio de login e limite de taxa em memória | reiniciar o processo zera os contadores |
| Remendo de `build_metadata` do SDK `mcp` | pode quebrar ou deixar de valer ao atualizar o SDK; há teste (`test_metadados_e_401`) |
| `validate_token_resource=False` | um token emitido para outro recurso seria aceito (só existe um recurso hoje) |
| Bots de admin gravam em qualquer lugar | admin tem `acesso` nulo; considerar uma conta não-admin para os bots |
| Aprendizados pendentes aparecem na busca | `FOTON_APRENDIZADO_EXIGE_REVISAO=false` por padrão; um bot pode influenciar outro antes da revisão |
| Registro dinâmico (RFC 7591) | padrão `fechado`; VPS e WSL usam `aprovacao` (aplicativo parado até um admin aprovar no portal, no máx. 20 aguardando, somem em 7 dias). `aberto` deixa qualquer site se registrar (a pessoa ainda precisa consentir): nunca na VPS; `foton diagnostico` alerta |
| Re-registro reaproveita cliente | um `POST /register` com o mesmo nome e as mesmas URIs de retorno recebe o `client_id` já aprovado; não dá acesso a nada além do que o `client_id` público já dá (o código volta só para essas URIs e a pessoa ainda consente) |
| Raiz do Caddy importada no Windows (WSL) | só vale para `localhost` daquela máquina; remover com `certutil -user -delstore Root "Caddy Local Authority"` se a WSL for desmontada |
| Backup da VPS desligado no painel | ativar antes de produção |

## Checklist de revisão

Use a skill `revisar-seguranca` ou o agente `revisor-de-seguranca` a cada mudança em
`oauth.py`, `auth.py`, `portal.py`, `base.py` (tabelas de usuários, sessões ou OAuth),
`servidor.py` (`_bot`, `_cofres`, `gravar_aprendizado`), `.gitignore` ou `deploy/`.
