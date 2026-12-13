# Validação local do Fóton numa VM

Primeira etapa antes da VPS: rodar servidor MCP + portal numa VM com a mesma
configuração (4 vCPU, 8 GB), **sem domínio e sem HTTPS**, acessando só pela
própria máquina. As senhas você digita só no terminal da VM.

O que muda em relação ao [deploy na VPS](DEPLOY.md):

| | VM local | VPS |
|---|---|---|
| Endereço | `http://localhost:8000` (túnel SSH) | `https://<DOMINIO>` |
| HTTPS / Caddy | não usa | usa (`--profile https`) |
| `FOTON_COOKIE_SEGURO` | `false` | `true` |
| `FOTON_HOSTS_PERMITIDOS` | vazio | o domínio |
| Firewall | não precisa abrir 80/443 | abre 80/443 |

### Se a VM for uma distribuição WSL (Windows)

- Trabalhe em `~` (ex.: `cd ~`), nunca em `/mnt/c/...`: o disco do Windows é lento e
  muda permissões.
- Ubuntu 24.04 no WSL já vem com systemd. Confira: `ps -p 1 -o comm=` deve mostrar `systemd`.
  Se não, crie `/etc/wsl.conf` com `[boot]` e `systemd=true` e rode `wsl --shutdown` no PowerShell.
- Use o Docker instalado **dentro** da WSL (passo 1). Se o Docker Desktop estiver com
  integração WSL ligada para esta distro, `docker version` já funciona e o passo de instalação
  pode ser pulado.
- O WSL encaminha `localhost`: abra `http://localhost:8000` direto no navegador do Windows,
  sem túnel SSH (passo 5).
- Para imitar a VPS (4 vCPU, 8 GB), opcional: em `C:\Users\<você>\.wslconfig` coloque
  `[wsl2]`, `memory=8GB`, `processors=4` e rode `wsl --shutdown`.

---

## 1. Na VM: Docker e código

A VM precisa de internet (imagens Docker e o modelo de embeddings, ~500 MB).

```bash
cat /etc/os-release                         # para saber qual sistema é
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker
docker run --rm hello-world

git clone https://github.com/gfmelo/smartsun-harness-project.git ~/foton && cd ~/foton
git checkout claude/project-thread-o5smsh
git -c user.name=local -c user.email=local@local pull --no-rebase --no-edit origin claude/project-thread-ljgd00   # junta o portal
mkdir -p dados conhecimento && sudo chown -R 1000:1000 dados
cp .env.example .env && chmod 600 .env
```

(Quando servidor e portal estiverem juntos na `main`, basta `git checkout main`.)

## 2. Estrutura dos cofres e `.env`

Copie `estrutura.yaml` (arquivos do projeto) para `~/foton/dados/estrutura.yaml`.

```bash
docker compose build
```

No `.env` (`nano .env`):

```ini
FOTON_TOKENS=
FOTON_DOMINIO=
FOTON_HOSTS_PERMITIDOS=
FOTON_URL_PUBLICA=http://localhost:8000
FOTON_ESTRUTURA=/dados/estrutura.yaml
FOTON_COFRES_PREVISTOS=administrativo,comercial,diretoria
FOTON_COOKIE_SEGURO=false
FOTON_COFRE_PADRAO=administrativo
```

## 3. Subir

```bash
docker compose up -d --build                 # sem --profile https
docker compose logs -f foton                 # 1a vez: baixa o modelo; Ctrl+C para sair
curl -s http://127.0.0.1:8000/saude          # {"ok":true,...}
```

> **Se o modelo não baixar (HTTP 429 do Hugging Face):** o download anônimo pode ser
> limitado e o contêiner fica reiniciando. Saídas: (a) crie um token de leitura grátis em
> huggingface.co e coloque `HF_TOKEN=<token>` no `.env`; ou (b) copie a pasta
> `dados/cache/fastembed` de uma máquina onde o modelo já baixou (ex.: a VM de validação).

## 4. Sua conta e documentos

```bash
docker compose exec foton foton usuario criar <SEU_EMAIL> --nome "Glaucio"   # senha no terminal
cp -r <pasta-com-rotinas>/administrativo ~/foton/conhecimento/
docker compose exec foton foton ingerir /conhecimento
docker compose exec foton foton estrutura
```

Pasta das rotinas: `conhecimento/administrativo/<financeiro|fiscal>/<atribuição>/arquivo.md`.

## 5. Abrir o portal no seu computador

A porta 8000 só escuta dentro da VM. Do **seu computador**, abra um túnel:

```bash
ssh -L 8000:127.0.0.1:8000 <usuario>@<IP_DA_VM>
```

Com o túnel aberto, acesse `http://localhost:8000` no navegador e entre com a
sua conta. (Se você usa o navegador dentro da VM, não precisa de túnel.)

## 6. Conectar um bot ou o Claude Code (OAuth)

Os bots entram com o login de uma pessoa (ver [OAUTH.md](OAUTH.md)). Cadastre o cliente:

```bash
docker compose exec foton foton cliente criar foton-claude-code --nome "Claude Code" --redirect http://localhost:8767/callback
```

No seu computador:

```bash
claude mcp add-json --scope user foton '{"type":"http","url":"http://localhost:8000/mcp","oauth":{"clientId":"foton-claude-code","callbackPort":8767}}'
```

Numa sessão nova do Claude Code: `/mcp` → `foton` → **Authenticate**. O navegador
abre o Fóton; entre com a sua conta e clique em Permitir. Depois peça ao Claude
para chamar a ferramenta `identidade`.

## 7. Medir a carga com o modelo real

O teste de carga usa tokens fixos (modo legado): gere 15 com `foton gerar-token`,
coloque no `FOTON_TOKENS` como `carga0:<t0>:administrativo,...`, rode
`docker compose up -d` e:

```bash
docker compose exec foton python scripts/teste_carga.py --token "<T0>,<T1>,...,<T14>" --bots 15 --chamadas 20
```

Anote `p50`, `p95` e `erros`. Depois tire os tokens de carga do `.env` e rejeite
os aprendizados `[carga]` (`foton listar --origem aprendizado --status pendente`,
`foton rejeitar <ID>`).

## Checklist da validação

- [ ] `/saude` responde
- [ ] login no portal com a sua conta; senha errada é recusada
- [ ] mapa mostra Administrativo > Financeiro e Fiscal com as atribuições; Comercial e Diretoria "em breve"
- [ ] busca no portal acha a rotina ingerida
- [ ] Claude Code entra por OAuth, `identidade` mostra o seu e-mail e escopo
- [ ] bot grava aprendizado só na sua atribuição; em outra, recebe erro
- [ ] revogar a conexão (`foton conexao revogar <id>`) derruba o bot
- [ ] aprendizado aparece como pendente; `foton aprovar` muda o status
- [ ] teste de carga com 15 bots: 0 erros, p95 anotado
- [ ] `deploy/backup.sh` gera o arquivo em `~/backups-foton/`
