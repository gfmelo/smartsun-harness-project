# Validação local do Fóton (WSL `harness-vps`)

A WSL é uma **cópia da VPS**: mesmo `docker-compose.yml`, mesma imagem (Python e
dependências com versão fixa), Caddy com HTTPS, cookie seguro, OAuth com aprovação do
admin e o mesmo `.env` com outro domínio. Tudo o que passar aqui deve passar na VPS.
As senhas você digita só no terminal.

## O que muda entre WSL e VPS

Só isto. Qualquer outra diferença é erro de configuração (confira com `foton diagnostico`).

| | WSL (validação) | VPS (HostGator) | Por quê |
|---|---|---|---|
| `FOTON_DOMINIO` | `localhost` | `foton.<dominio>` | não há domínio público na WSL |
| `FOTON_URL_PUBLICA` | `https://localhost` | `https://<DOMINIO>` | idem |
| `FOTON_HOSTS_PERMITIDOS` | `localhost,127.0.0.1:*` | `<DOMINIO>,127.0.0.1:*` | idem |
| Certificado HTTPS | autoridade interna do Caddy (importar a raiz no Windows) | Let's Encrypt | Let's Encrypt exige domínio público |
| Firewall | nenhum (WSL só é vista pelo Windows) | ufw/firewalld com SSH, 80, 443 | VPS exposta à internet |
| Usuário Linux | `glauc` | `foton` | máquina diferente |
| Backup do provedor | não há | painel HostGator | só na VPS |
| Recursos | `.wslconfig` com 4 CPUs e 8 GB (recomendado) | 4 vCPU, 8 GB | imitar a VPS |
| Clientes OAuth com URI fixa | os mesmos | os mesmos | `foton cliente criar` igual nos dois |

Iguais nos dois: `FOTON_COOKIE_SEGURO=true`, `FOTON_OAUTH_REGISTRO=aprovacao`,
`FOTON_TOKENS` vazio (fora do teste de carga), `FOTON_ESTRUTURA=/dados/estrutura.yaml`,
limpeza e auditoria, modelo de embeddings e cache, backup por `deploy/backup.sh` + cron.

### Preparar a WSL (uma vez)

- Trabalhe em `~` (ex.: `cd ~/foton`), nunca em `/mnt/c/...`.
- Ubuntu 24.04 no WSL já vem com systemd: `ps -p 1 -o comm=` deve mostrar `systemd`.
- Use o Docker instalado **dentro** da WSL.
- Para imitar a VPS: em `C:\Users\<você>\.wslconfig` coloque `[wsl2]`, `memory=8GB`,
  `processors=4` e rode `wsl --shutdown` no PowerShell.
- O WSL encaminha `localhost`: `https://localhost` abre direto no navegador do Windows.
  As portas 80 e 443 do Windows precisam estar livres (IIS, Skype antigo etc. ocupam).

---

## 1. Código no mesmo commit que irá para a VPS

```bash
cd ~/foton
git fetch origin <BRANCH_DE_DEPLOY> && git checkout -B deploy FETCH_HEAD
git rev-parse --short HEAD          # anote: a VPS deve rodar este mesmo commit
mkdir -p dados conhecimento && sudo chown -R 1000:1000 dados
```

## 2. `.env`

Se já existe um `.env` antigo, guarde-o (`cp .env .env.antigo`) e recomece do modelo:

```bash
cp .env.example .env && chmod 600 .env && nano .env
```

```ini
FOTON_DOMINIO=localhost
FOTON_URL_PUBLICA=https://localhost
FOTON_HOSTS_PERMITIDOS=localhost,127.0.0.1:*
FOTON_COOKIE_SEGURO=true
FOTON_ESTRUTURA=/dados/estrutura.yaml
FOTON_OAUTH_REGISTRO=aprovacao
FOTON_TOKENS=
```

`estrutura.yaml` (arquivos do projeto) vai em `~/foton/dados/estrutura.yaml`. O cache
do modelo já está em `dados/cache/fastembed` desde a primeira validação.

## 3. Subir

```bash
docker compose down                         # derruba a versão antiga (os dados ficam)
docker compose up -d --build                # Fóton + Caddy
docker compose ps                           # foton (healthy) e caddy (running)
docker compose exec foton foton diagnostico # sem linhas ATENÇÃO
curl -s http://127.0.0.1:8000/saude         # {"ok":true,"versao":"0.10.0"}
curl -sk https://localhost/saude            # mesma resposta, agora pelo Caddy
```

## 4. Confiar no certificado local no Windows

O Caddy cria uma autoridade própria para `localhost`. Exporte a raiz para o Windows:

```bash
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt /mnt/c/foton-validacao/caddy-raiz-local.crt
```

No **PowerShell do Windows** (sem administrador; o Windows pede confirmação):

```powershell
certutil -user -addstore Root C:\foton-validacao\caddy-raiz-local.crt
# para clientes em Node (Claude Code, OpenBot), abra um terminal novo depois disto:
setx NODE_EXTRA_CA_CERTS C:\foton-validacao\caddy-raiz-local.crt
```

Feche e abra o navegador e acesse `https://localhost`: cadeado sem aviso.
Para desfazer: `certutil -user -delstore Root "Caddy Local Authority"`.

## 5. Conta e documentos

```bash
docker compose exec foton foton usuario listar
# se ainda não tiver conta: docker compose exec foton foton usuario criar <SEU_EMAIL> --nome "Glaucio" --admin
docker compose exec foton foton ingerir /conhecimento
docker compose exec foton foton estrutura
docker compose exec foton foton buscar "como fazer a conciliação bancária"
```

Pasta das rotinas: `conhecimento/administrativo/<financeiro|fiscal>/<atribuição>/arquivo.md`.

## 6. OAuth: OpenBot com aprovação do admin

1. No OpenBot, use o MCP `https://localhost/mcp` e clique em conectar.
2. O navegador abre a página do Fóton "Aplicativo aguardando aprovação".
3. No portal (`https://localhost`), **Conta ▾ > Usuários e acessos > Aplicativos
   autorizados**: o OpenBot aparece como **Aguardando aprovação**. Confira a URI de
   retorno e clique em **Aprovar**.
4. Conecte de novo no OpenBot, entre com a sua conta e clique em **Autorizar acesso**.
5. Peça ao agente a ferramenta `identidade`: deve mostrar o seu e-mail e os escopos.

O OpenBot se registra de novo a cada login; o Fóton devolve o mesmo `client_id` enquanto o nome
e a URI de retorno forem os mesmos, então basta aprovar uma vez. Se a porta mudar, é um cliente novo. Um OpenBot que se
registrou na v0.3 (registro aberto) continua ativo depois da atualização; para ensaiar o
fluxo da VPS, desative-o no portal e conecte de novo.

Claude Code (client_id fixo):

```bash
docker compose exec foton foton cliente criar foton-claude-code --nome "Claude Code" --redirect http://localhost:8767/callback
```

```bash
claude mcp add-json --scope user foton '{"type":"http","url":"https://localhost/mcp","oauth":{"clientId":"foton-claude-code","callbackPort":8767}}'
```

## 7. Carga com o modelo real

Igual ao [passo 9 do DEPLOY.md](DEPLOY.md#9-medição-de-carga-com-o-modelo-real): 15
tokens temporários em `FOTON_TOKENS`, `scripts/teste_carga.py`, depois apagar os tokens e
rejeitar os aprendizados `[carga]`. O teste vai direto na porta 8000 (sem o Caddy), igual na VPS.

## 8. Backup e restauração

```bash
~/foton/deploy/backup.sh                    # ~/backups-foton/foton-<data>.tar.gz + .sha256
tar -tzf ~/backups-foton/foton-*.tar.gz | grep -c .env   # 0: o .env não vai no backup
~/foton/deploy/restaurar.sh ~/backups-foton/foton-<data>.tar.gz
~/foton/deploy/instalar-rotinas.sh          # cron diário (precisa do systemd/cron ativos na WSL)
```

## Checklist da validação

- [ ] `foton diagnostico` sem `ATENÇÃO`; só `url_publica` e `hosts_permitidos` diferem da VPS
- [ ] `/saude` responde em `http://127.0.0.1:8000` e em `https://localhost`
- [ ] login no portal por `https://localhost`; senha errada é recusada
- [ ] mapa do portal mostra Administrativo > Financeiro e Fiscal (vêm do `estrutura.yaml`; `foton estrutura` só lista o que tem documento); Comercial e Diretoria "em breve"
- [ ] busca no portal acha a rotina ingerida
- [ ] OpenBot: registro fica aguardando, admin aprova, conexão funciona, `identidade` ok
- [ ] agente grava aprendizado só na sua atribuição; em outra, recebe erro
- [ ] revogar a conexão (portal ou `foton conexao revogar <id>`) derruba o agente
- [ ] teste de carga com 15 agentes: 0 erros, p95 anotado; tokens de carga apagados depois
- [ ] `deploy/backup.sh` gera o arquivo sem `.env`; `deploy/restaurar.sh` volta o banco
- [ ] `foton limpar` roda sem erro
