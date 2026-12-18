# Deploy do Fóton na VPS (HostGator)

Passo a passo para o deploy na VPS. Antes, valide numa VM local: [VALIDACAO-LOCAL.md](VALIDACAO-LOCAL.md). Quem executa digita as senhas **só no
terminal da VPS**. Nunca cole senha, chave SSH ou token em chat ou e-mail.

Valores que você precisa ter em mãos (não ficam neste repositório):

| O quê | Onde achar |
|---|---|
| `<IP>` | painel da HostGator, "Informações sobre a VPS" |
| `<PORTA_SSH>` | painel da HostGator, "Acesso SSH" (não é a 22) |
| `<DOMINIO>` | ex.: `foton.smartsun.com.br`, a definir |
| `<SEU_EMAIL>` | e-mail do seu login no portal |

---

## 0. Antes de começar

1. **Domínio:** no painel DNS do domínio, crie um registro **A** de `<DOMINIO>`
   para `<IP>`. Pode levar de minutos a algumas horas para propagar. Confira com
   `nslookup <DOMINIO>` no seu computador.
2. **Backup do provedor:** no painel da HostGator, em "Backup", clique em
   **Ativar**. Hoje ele está desligado.
3. **Chave SSH no seu computador** (se ainda não tiver):
   ```bash
   ssh-keygen -t ed25519 -C "foton-vps"      # Enter para aceitar o caminho; crie uma frase-senha
   ```

## 1. Primeiro acesso e usuário sem root

```bash
ssh -p <PORTA_SSH> root@<IP>
cat /etc/os-release          # anote o sistema: Ubuntu/Debian ou AlmaLinux/Rocky
```

Se aparecer **cPanel/WHM** instalado, pare aqui e avise: ele ocupa as portas
80/443 e muda o passo 4.

Crie o usuário `foton` (a senha você digita no terminal):

```bash
# Ubuntu/Debian
adduser foton && usermod -aG sudo foton
# AlmaLinux/Rocky
adduser foton && passwd foton && usermod -aG wheel foton
```

Do **seu computador**, copie a chave e teste o login sem fechar a sessão root:

```bash
ssh-copy-id -p <PORTA_SSH> foton@<IP>
ssh -p <PORTA_SSH> foton@<IP>       # deve entrar sem pedir a senha da conta
```

Só depois que o login com chave funcionar, desligue o login de root e por senha:

```bash
sudo sed -i 's/^#\?PermitRootLogin.*/PermitRootLogin no/; s/^#\?PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config
sudo systemctl restart sshd || sudo systemctl restart ssh
```

Mantenha uma sessão aberta e teste um novo login antes de sair.

## 2. Atualizações e firewall

```bash
# Ubuntu/Debian
sudo apt update && sudo apt -y upgrade && sudo apt -y install git ufw unattended-upgrades
sudo ufw allow <PORTA_SSH>/tcp && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp
sudo ufw enable && sudo ufw status

# AlmaLinux/Rocky
sudo dnf -y upgrade && sudo dnf -y install git firewalld dnf-automatic
sudo systemctl enable --now firewalld dnf-automatic.timer
sudo firewall-cmd --permanent --add-port=<PORTA_SSH>/tcp --add-service=http --add-service=https
sudo firewall-cmd --reload && sudo firewall-cmd --list-all
```

A porta 8000 do Fóton **não** é aberta: ela só escuta em 127.0.0.1 e o Caddy
faz a ponte com HTTPS.

## 3. Docker

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker foton
sudo systemctl enable --now docker
exit                                  # saia e entre de novo para valer o grupo docker
ssh -p <PORTA_SSH> foton@<IP>
docker run --rm hello-world
```

## 4. Código e configuração

O código vai no mesmo commit validado na WSL (anote o `git rev-parse --short HEAD` de lá).

```bash
cd ~ && git clone https://github.com/gfmelo/smartsun-harness-project.git foton && cd foton
git checkout <BRANCH_DE_DEPLOY>          # e confira: git rev-parse --short HEAD  (igual ao da WSL)
mkdir -p dados conhecimento && sudo chown -R 1000:1000 dados
cp .env.example .env && chmod 600 .env
```

Coloque a estrutura dos cofres em `~/foton/dados/estrutura.yaml` (o arquivo
`estrutura.yaml` está nos arquivos do projeto, fora do Git). Do seu computador:

```bash
scp -P <PORTA_SSH> estrutura.yaml foton@<IP>:~/foton/dados/
```

Edite o `.env` com `nano .env`. Ele é o mesmo da WSL, só com o domínio trocado
(diferenças em [VALIDACAO-LOCAL.md](VALIDACAO-LOCAL.md#o-que-muda-entre-wsl-e-vps)):

```ini
FOTON_DOMINIO=<DOMINIO>
FOTON_URL_PUBLICA=https://<DOMINIO>
FOTON_HOSTS_PERMITIDOS=<DOMINIO>,127.0.0.1:*
FOTON_COOKIE_SEGURO=true
FOTON_ESTRUTURA=/dados/estrutura.yaml
FOTON_OAUTH_REGISTRO=aprovacao
FOTON_TOKENS=
```

**Agentes não usam token fixo.** Cada agente entra por OAuth com o login de uma pessoa (passo 6).
`FOTON_TOKENS` fica vazio; só se enche temporariamente no teste de carga (passo 9).

### Modelo de embeddings sem depender do Hugging Face

O download anônimo do modelo (~500 MB) pode levar HTTP 429. O jeito mais previsível é
levar o cache que já funciona na WSL. **Na WSL:**

```bash
cd ~/foton && tar -czf ~/modelo-fastembed.tar.gz -C dados cache/fastembed
```

Copie `modelo-fastembed.tar.gz` para a VPS (`scp -P <PORTA_SSH> ... foton@<IP>:~/`) e, **na VPS:**

```bash
cd ~/foton && tar -xzf ~/modelo-fastembed.tar.gz -C dados && sudo chown -R 1000:1000 dados
```

Com o cache no lugar, o Fóton não acessa o Hugging Face (ele procura o cache primeiro).
Para garantir, ponha `FOTON_MODELO_OFFLINE=true` no `.env`. Alternativa: um token de
**leitura** do Hugging Face em `HF_TOKEN=` (digite no `.env`, nunca em chat); depois do
primeiro download ele pode ser apagado.

## 5. Subir

```bash
docker compose up -d --build              # Fóton + Caddy; imagem e dependências com versão fixa
docker compose logs -f foton              # Ctrl+C para sair
docker compose exec foton foton diagnostico
curl -s http://127.0.0.1:8000/saude       # {"ok":true,"versao":"0.10.0"}
curl -sI https://<DOMINIO>/saude          # HTTP/2 200, certificado emitido pelo Caddy
```

`foton diagnostico` mostra a configuração sem segredos. Compare com a saída da WSL: só
podem mudar as linhas `url_publica` e `hosts_permitidos`, e não pode haver linha `ATENÇÃO`.

## 6. Sua conta no portal e os agentes

```bash
docker compose exec foton foton usuario criar <SEU_EMAIL> --nome "Glaucio" --admin
# a senha (mín. 10 caracteres) é pedida no terminal, duas vezes
docker compose exec foton foton usuario listar
```

Entre em `https://<DOMINIO>`. Para outras pessoas use `--acesso administrativo/financeiro`
(ou o portal: Conta ▾ > Usuários e acessos).

**Agentes por OAuth** ([OAUTH.md](OAUTH.md)):

- **OpenBot** (se registra sozinho): no OpenBot, adicione o MCP `https://<DOMINIO>/mcp` e
  clique em conectar. A primeira tentativa abre a página "Aplicativo aguardando aprovação". No portal,
  Conta ▾ > Usuários e acessos > Aplicativos autorizados, clique em **Aprovar** (confira a
  URI de retorno). Conecte de novo, entre com a conta da pessoa e autorize.
- **Claude Code / Claude.ai** (client_id fixo):
  ```bash
  docker compose exec foton foton cliente criar foton-claude-code --nome "Claude Code" --redirect http://localhost:8767/callback
  docker compose exec foton foton cliente criar foton-claude-ai --nome "Claude.ai" \
    --redirect https://claude.ai/api/mcp/auth_callback --redirect https://claude.com/api/mcp/auth_callback
  ```

Recomendado: cada agente conecta com uma conta **não-admin** que só tem as atribuições dele
(o admin grava em qualquer lugar).

## 7. Documentos

Envie as rotinas para `~/foton/conhecimento/administrativo/<setor>/<atribuição>/`
e indexe:

```bash
scp -P <PORTA_SSH> -r administrativo foton@<IP>:~/foton/conhecimento/
docker compose exec foton foton ingerir /conhecimento
docker compose exec foton foton estrutura
docker compose exec foton foton buscar "como fazer a conciliação bancária"
```

## 8. Backup e manutenção

```bash
~/foton/deploy/backup.sh                  # teste: gera ~/backups-foton/foton-<data>.tar.gz + .sha256
~/foton/deploy/instalar-rotinas.sh        # cron diário às 03:30, guarda 14 dias
```

- O backup leva o banco (cópia consistente, conferida com `integrity_check`), `conhecimento/`
  e `dados/estrutura.yaml`. **Não leva o `.env`**: guarde uma cópia dele no cofre de senhas.
- Restaurar: `~/foton/deploy/restaurar.sh ~/backups-foton/foton-<data>.tar.gz` (o banco
  anterior fica em `dados/foton.db.antes-da-restauracao`).
- O backup da HostGator (passo 0) cobre o disco inteiro. Para ter cópia fora da VPS, baixe
  de vez em quando com `scp`.
- A limpeza do banco roda sozinha dentro do Fóton (tokens OAuth vencidos ou revogados,
  pedidos e sessões velhos, apps não aprovados em 7 dias, auditoria com mais de
  `FOTON_AUDITORIA_DIAS`). Manual: `docker compose exec foton foton limpar`.
- Logs dos contêineres giram sozinhos (5 arquivos de 10 MB cada).

## 9. Medição de carga com o modelo real

O teste usa o modo legado (token fixo) e por isso é **temporário**. Gere 15 tokens
(`docker compose exec foton foton gerar-token`), coloque no `.env` como
`FOTON_TOKENS=carga0:<T0>:administrativo,...,carga14:<T14>:administrativo`,
rode `docker compose up -d` e:

```bash
docker compose exec foton python scripts/teste_carga.py --token "<T0>,<T1>,...,<T14>" --agentes 15 --chamadas 20
```

Anote `p50`, `p95` e `erros` (referência na WSL: 0 erros, p95 ~345 ms). Depois **apague
`FOTON_TOKENS`** do `.env`, rode `docker compose up -d` e rejeite os aprendizados `[carga]`:

```bash
docker compose exec foton foton listar --origem aprendizado --status pendente
docker compose exec foton foton rejeitar <ID>
```

## 10. Atualizar depois

Valide primeiro na WSL. Depois, na VPS, no mesmo commit:

```bash
cd ~/foton && ~/foton/deploy/backup.sh && git pull && docker compose up -d --build
docker compose exec foton foton diagnostico
```

## Sem domínio (acesso pelo IP)

Enquanto não houver domínio, o Fóton pode ficar em `https://<IP>` com certificado de verdade: o
Let's Encrypt emite certificado para IP no perfil `shortlived` (vale ~6 dias, o Caddy renova
sozinho). No `.env`:

```ini
FOTON_DOMINIO=<IP>
FOTON_TLS=ip
FOTON_URL_PUBLICA=https://<IP>
FOTON_HOSTS_PERMITIDOS=<IP>,127.0.0.1:*
FOTON_COOKIE_SEGURO=true
```

- Portas 80 e 443 abertas para a internet (o Let's Encrypt valida por elas).
- O Let's Encrypt emite no máximo 5 certificados para o mesmo IP por semana: não apague o volume
  `caddy_data` (`docker compose down -v`) à toa.
- Se o certificado não sair (`docker compose logs caddy`), use `FOTON_TLS=interno`: HTTPS com a
  autoridade do Caddy. O navegador avisa até a raiz ser importada (como na WSL: `docker compose cp
  caddy:/data/caddy/pki/authorities/local/root.crt .` e `certutil -user -addstore Root ...`), e
  clientes em Node precisam de `NODE_EXTRA_CA_CERTS`. Nunca use HTTP puro: senhas, cookies e
  tokens passam por essa conexão.

**Quando o domínio chegar:** registro A para o IP; no `.env` troque `FOTON_DOMINIO`,
`FOTON_URL_PUBLICA` e `FOTON_HOSTS_PERMITIDOS` para o domínio e apague `FOTON_TLS`;
`docker compose up -d`. O emissor OAuth muda junto com a URL: cada agente e aplicativo precisa ser
configurado com o endereço novo e conectar de novo (as URLs `/a/...` mantêm o token, só muda o
começo). Usuários, agentes e documentos ficam.

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| Caddy não emite certificado | DNS ainda não aponta para `<IP>` ou portas 80/443 fechadas |
| `421`/`400` Invalid Host | `FOTON_HOSTS_PERMITIDOS` sem o domínio |
| `401` nos agentes | acesso venceu ou foi revogado: conectar de novo no aplicativo |
| página "Aplicativo aguardando aprovação" ao conectar | aprovar o aplicativo no portal e conectar de novo |
| contêiner reiniciando com erro do modelo | cache ausente e download bloqueado (429): ver "Modelo de embeddings" no passo 4 |
| `429` nos agentes | mais de 120 chamadas/min do mesmo agente |
| `permission denied` em `dados/` | faltou `sudo chown -R 1000:1000 dados` |

## Atualizar para a v0.5 (catálogo de agentes)

A v0.5 cria as tabelas `agentes`, `agente_versoes` e `agente_propostas` na subida (faça o backup antes) e
liga `FOTON_MCP_ACESSO=agentes`: **conexões OAuth sem agente vinculado e tokens de `FOTON_TOKENS` param de
acessar o MCP**. Antes de atualizar a VPS, decida um dos caminhos:

1. Cadastrar os agentes no portal (aba Agentes) e entregar a URL de cada um ao cliente; ou
2. Vincular o aplicativo OAuth que já está aprovado (ex.: o do OpenBot) a um agente cadastrado; ou
3. Manter o comportamento antigo por um tempo com `FOTON_MCP_ACESSO=aberto` no `.env`.

O token da URL do agente vai no caminho: o Fóton esconde esse trecho do log de acesso. Não ligue log
de acesso no Caddy sem filtrar `/a/`.

