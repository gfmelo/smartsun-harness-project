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

```bash
cd ~ && git clone https://github.com/gfmelo/smartsun-harness-project.git foton && cd foton
git checkout <BRANCH_DE_DEPLOY>
mkdir -p dados conhecimento && sudo chown -R 1000:1000 dados
cp .env.example .env && chmod 600 .env
```

Coloque a estrutura dos cofres em `~/foton/dados/estrutura.yaml` (o arquivo
`estrutura.yaml` está nos arquivos do projeto, fora do Git). Do seu computador:

```bash
scp -P <PORTA_SSH> estrutura.yaml foton@<IP>:~/foton/dados/
```

Gere um token para cada bot (rode uma vez por bot):

```bash
docker compose build
docker compose run --rm foton foton gerar-token
```

Edite o `.env` com `nano .env`:

```ini
FOTON_TOKENS=grok:<TOKEN1>:administrativo,openbot:<TOKEN2>:administrativo
FOTON_DOMINIO=<DOMINIO>
FOTON_HOSTS_PERMITIDOS=<DOMINIO>,127.0.0.1:*
FOTON_URL_PUBLICA=https://<DOMINIO>
FOTON_ESTRUTURA=/dados/estrutura.yaml
FOTON_COFRES_PREVISTOS=administrativo,comercial,diretoria
FOTON_COOKIE_SEGURO=true
FOTON_COFRE_PADRAO=administrativo
```

Os tokens vão para os bots por um canal seguro (cofre de senhas), nunca por chat.

## 5. Subir

```bash
docker compose --profile https up -d --build
docker compose logs -f foton         # na 1a vez baixa o modelo (~500 MB); Ctrl+C para sair
curl -s http://127.0.0.1:8000/saude  # {"ok":true,...}
curl -sI https://<DOMINIO>/saude     # HTTP/2 200, certificado emitido pelo Caddy
```

> **Se o modelo não baixar (HTTP 429 do Hugging Face):** o download anônimo pode ser
> limitado e o contêiner fica reiniciando. Saídas: (a) crie um token de leitura grátis em
> huggingface.co e coloque `HF_TOKEN=<token>` no `.env`; ou (b) copie a pasta
> `dados/cache/fastembed` de uma máquina onde o modelo já baixou (ex.: a VM de validação).

## 6. Sua conta no portal

```bash
docker compose exec foton foton usuario criar <SEU_EMAIL> --nome "Glaucio"
# a senha (mín. 10 caracteres) é pedida no terminal, duas vezes
docker compose exec foton foton usuario listar
```

Sem `--cofres` a conta vê todos os cofres (administrador). Para outras
pessoas use `--cofres administrativo`. Entre em `https://<DOMINIO>`.

## 7. Documentos

Envie as rotinas para `~/foton/conhecimento/administrativo/<setor>/<atribuição>/`
e indexe:

```bash
scp -P <PORTA_SSH> -r administrativo foton@<IP>:~/foton/conhecimento/
docker compose exec foton foton ingerir /conhecimento
docker compose exec foton foton estrutura
docker compose exec foton foton buscar "como fazer a conciliação bancária"
```

## 8. Backup diário

```bash
crontab -e
# adicione a linha:
30 3 * * * $HOME/foton/deploy/backup.sh >> $HOME/foton/dados/backup.log 2>&1
```

Teste uma vez com `~/foton/deploy/backup.sh` e confira em `~/backups-foton/`.
O backup da HostGator (passo 0) cobre o disco inteiro; este cobre o banco com
cópia consistente. Para ter cópia fora da VPS, baixe de vez em quando com `scp`.

## 9. Medição de carga com o modelo real

Adicione 15 tokens temporários (`carga0` a `carga14`) ao `FOTON_TOKENS`, rode
`docker compose up -d` e:

```bash
T=$(python3 -c "print(','.join('<TOKEN_CARGA_%d>' % i for i in range(15)))")   # troque pelos tokens reais
docker compose exec foton python scripts/teste_carga.py --token "$T" --bots 15 --chamadas 20
```

Anote `p50`, `p95` e `erros`. Depois **remova os tokens de carga** do `.env`,
rode `docker compose up -d` e rejeite os aprendizados `[carga]`:

```bash
docker compose exec foton foton listar --origem aprendizado --status pendente
docker compose exec foton foton rejeitar <ID>
```

## 10. Atualizar depois

```bash
cd ~/foton && git pull && docker compose --profile https up -d --build
```

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| Caddy não emite certificado | DNS ainda não aponta para `<IP>` ou portas 80/443 fechadas |
| `421`/`400` Invalid Host | `FOTON_HOSTS_PERMITIDOS` sem o domínio |
| `401` nos bots | token errado ou não está em `FOTON_TOKENS` |
| `429` nos bots | mais de 120 chamadas/min do mesmo bot |
| `permission denied` em `dados/` | faltou `sudo chown -R 1000:1000 dados` |
