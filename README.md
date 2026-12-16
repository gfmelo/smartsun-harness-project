# Fóton

**A base de conhecimento dos agentes da SmartSun.** Energia que pensa.

Fóton é um servidor [MCP](https://modelcontextprotocol.io) com RAG: guarda as
rotinas, processos e regras da SmartSun e deixa os agentes (Grok Bot, Open Bot ou
qualquer cliente MCP) consultarem e registrarem novos aprendizados.

```
Equipe ──rotinas──▶ conhecimento/ ──foton ingerir──▶ ┌──────────────┐
                                                     │  Fóton (MCP) │ ◀──buscar── Agentes
                                                     │ SQLite+vetor │ ──gravar──▶
                                                     └──────────────┘
```

## Organização: cofre > setor > atribuição

O conhecimento é dividido em **cofres** (Administrativo agora; Comercial,
Diretoria etc. depois). Dentro de cada cofre há **setores** e, dentro deles,
**atribuições** ligadas a cada setor. Paralelo com o
Brainiac da Softcom: cofre = cofre, setor = squad, atribuição = produto.

```
administrativo                 <- cofre
  financeiro                   <- setor
    contas-a-pagar             <- atribuição
    conciliacao-bancaria
    usinas
    custos-fixos
  fiscal                       <- setor ("Processos" no levantamento financeiro)
    recebimento-de-documentos
    entrada-de-notas
    escrituracao-sped
comercial, diretoria...        <- cofres futuros
```

Por enquanto o cofre Administrativo tem só os setores **Financeiro** e
**Fiscal**. As atribuições acima foram tiradas do levantamento de processos e
confirmadas (13/dez); cada setor tem um `_LEIA-ME.md`
em `conhecimento/` com essa lista.

Cada agente só enxerga os cofres liberados no seu token.

## Ferramentas MCP

| Ferramenta | O que faz |
|---|---|
| `estrutura_conhecimento()` | Árvore cofre > setor > atribuição com contagem de documentos |
| `buscar_conhecimento(pergunta, cofre?, setor?, atribuicao?, limite?, incluir_pendentes?)` | Busca híbrida (significado + palavras) e devolve os trechos mais relevantes |
| `ler_documento(documento_id)` | Texto completo de um documento |
| `listar_documentos(cofre?, setor?, atribuicao?, origem?)` | O que existe na base |
| `gravar_aprendizado(titulo, conteudo, setor, atribuicao?, cofre?, tags?, fonte?)` | O agente registra algo novo; entra como **pendente** |

Ingerir documentos e aprovar/rejeitar aprendizados ficam **só na linha de
comando**, fora do alcance dos agentes.

## Como funciona

- **Armazenamento:** um único arquivo SQLite (`dados/foton.db`) com
  [sqlite-vec](https://github.com/asg017/sqlite-vec) para vetores e FTS5 para
  palavras. Backup = copiar a pasta `dados/`.
- **Embeddings:** [fastembed](https://github.com/qdrant/fastembed) em CPU, modelo
  multilingual `paraphrase-multilingual-MiniLM-L12-v2` (bom em português, cabe
  folgado numa VPS de 4 vCPU / 8 GB). Baixado na primeira execução.
- **Busca:** une ranking vetorial e ranking por palavras (Reciprocal Rank Fusion).
  Busca sem acento encontra texto com acento.
- **Trechos:** os documentos são divididos pelos títulos (`#`, `##`), então cada
  trecho sabe em que seção da rotina está.
- **Formatos aceitos:** `.md`, `.txt`, `.pdf` (com texto, não escaneado), `.docx`.
- **Transporte:** Streamable HTTP em `/mcp`, com token por agente
  (`Authorization: Bearer <token>`). Também roda em stdio para uso local.
- **Login dos agentes por OAuth:** o agente entra com o login de uma pessoa do portal e herda
  o acesso dela (lê os cofres dela, grava só nas atribuições dela). Ver [docs/OAUTH.md](docs/OAUTH.md).
- **Limites por agente:**
  Cada agente tem até 120 requisições por minuto (responde 429 acima disso) e
  até 50 aprendizados por dia. Configurável no `.env`.
- **Concorrência:** testado com 15 agentes simultâneos (300 chamadas, 0 erros,
  95% abaixo de 150 ms) e 30 agentes (95% abaixo de 240 ms), com embedder de
  teste. Para medir na VPS com o modelo real: `scripts/teste_carga.py`.

## Organização do conhecimento

```
conhecimento/
  _LEIA-ME.md                      <- arquivos com "_" não são indexados
  administrativo/                  <- cofre
    financeiro/                    <- setor
      contas-a-pagar/              <- atribuição
        rotina-diaria.md
      levantamento-financeiro.pdf  <- sem atribuição
    fiscal/                        <- setor
      entrada-de-notas/
        nf-weg-triangulacao.md
```

As pastas definem cofre, setor e atribuição; o cabeçalho YAML (`cofre:`,
`setor:`, `atribuicao:`), se houver, vale mais que as pastas.

Markdown com cabeçalho YAML (modelo de rotina do Fóton) tem `titulo`, `setor` e
`palavras_chave` aproveitados na indexação.

## Rodar na VPS (Docker)

```bash
git clone https://github.com/gfmelo/smartsun-harness-project.git foton && cd foton
cp .env.example .env && chmod 600 .env          # preencha domínio e URL (ver o próprio arquivo)
docker compose up -d --build                    # Fóton + Caddy (HTTPS)
docker compose exec foton foton ingerir /conhecimento
docker compose exec foton foton buscar "como fazer a conciliação bancária"
```

O Caddy sobe sempre junto (HTTPS). Na VPS ele usa o domínio de `FOTON_DOMINIO`; na
validação local, `FOTON_DOMINIO=localhost`. Passo a passo: [docs/DEPLOY.md](docs/DEPLOY.md)
e [docs/VALIDACAO-LOCAL.md](docs/VALIDACAO-LOCAL.md). Os agentes entram por OAuth
([docs/OAUTH.md](docs/OAUTH.md)); tokens fixos (`FOTON_TOKENS`) são só modo legado.

Sem Docker: `python -m venv .venv && .venv/bin/pip install .` e use
`deploy/foton.service` (systemd).

## Rodar local (desenvolvimento)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
export FOTON_TOKENS=dev:segredo
foton ingerir conhecimento/
foton servir                    # http://127.0.0.1:8000/mcp
```

## Conectar um agente

Qualquer cliente MCP com Streamable HTTP:

```json
{
  "mcpServers": {
    "foton": {
      "type": "http",
      "url": "https://foton.seu-dominio.com.br/mcp",
      "headers": { "Authorization": "Bearer <token-do-agente>" }
    }
  }
}
```

## Revisar aprendizados dos agentes

```bash
foton estrutura
foton listar --origem aprendizado --status pendente
foton ver 42
foton aprovar 42      # ou: foton rejeitar 42
```

Por padrão os pendentes já aparecem na busca, marcados como `pendente`. Com
`FOTON_APRENDIZADO_EXIGE_REVISAO=true`, só os aprovados aparecem.

## Suposições desta primeira versão

Ver [docs/SUPOSICOES.md](docs/SUPOSICOES.md).
