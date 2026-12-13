# Fóton

**A base de conhecimento dos agentes da SmartSun.** Energia que pensa.

Fóton é um servidor [MCP](https://modelcontextprotocol.io) com RAG: guarda as
rotinas, processos e regras da SmartSun e deixa os bots (Grok Bot, Open Bot ou
qualquer cliente MCP) consultarem e registrarem novos aprendizados.

```
Equipe ──rotinas──▶ conhecimento/ ──foton ingerir──▶ ┌──────────────┐
                                                     │  Fóton (MCP) │ ◀──buscar── Bots
                                                     │ SQLite+vetor │ ──gravar──▶
                                                     └──────────────┘
```

## Ferramentas MCP

| Ferramenta | O que faz |
|---|---|
| `buscar_conhecimento(pergunta, setor?, limite?, incluir_pendentes?)` | Busca híbrida (significado + palavras) e devolve os trechos mais relevantes |
| `ler_documento(documento_id)` | Texto completo de um documento |
| `listar_documentos(setor?, origem?)` | O que existe na base |
| `gravar_aprendizado(titulo, conteudo, setor?, tags?, fonte?)` | O bot registra algo novo; entra como **pendente** |

Ingerir documentos e aprovar/rejeitar aprendizados ficam **só na linha de
comando**, fora do alcance dos bots.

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
- **Transporte:** Streamable HTTP em `/mcp`, com token por bot
  (`Authorization: Bearer <token>`). Também roda em stdio para uso local.

## Organização do conhecimento

```
conhecimento/
  _LEIA-ME.md              <- arquivos com "_" não são indexados
  administrativo/          <- a pasta define o setor (o cabeçalho YAML, se houver, vale mais)
    levantamento-financeiro.md
    conciliacao-bancaria.docx
```

Markdown com cabeçalho YAML (modelo de rotina do Fóton) tem `titulo`, `setor` e
`palavras_chave` aproveitados na indexação.

## Rodar na VPS (Docker)

```bash
git clone https://github.com/gfmelo/smartsun-harness-project.git foton && cd foton
cp .env.example .env
docker compose run --rm foton foton gerar-token   # gere um token por bot e coloque no .env
docker compose up -d --build
docker compose exec foton foton ingerir /conhecimento
docker compose exec foton foton buscar "como fazer a conciliação bancária"
```

Para HTTPS com domínio próprio, preencha `FOTON_DOMINIO` e
`FOTON_HOSTS_PERMITIDOS` no `.env` e suba com `docker compose --profile https up -d`.
Se preencher `FOTON_HOSTS_PERMITIDOS`, inclua também `127.0.0.1:*` para testes locais.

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

## Conectar um bot

Qualquer cliente MCP com Streamable HTTP:

```json
{
  "mcpServers": {
    "foton": {
      "type": "http",
      "url": "https://foton.seu-dominio.com.br/mcp",
      "headers": { "Authorization": "Bearer <token-do-bot>" }
    }
  }
}
```

## Revisar aprendizados dos bots

```bash
foton listar --origem aprendizado --status pendente
foton ver 42
foton aprovar 42      # ou: foton rejeitar 42
```

Por padrão os pendentes já aparecem na busca, marcados como `pendente`. Com
`FOTON_APRENDIZADO_EXIGE_REVISAO=true`, só os aprovados aparecem.

## Suposições desta primeira versão

Ver [docs/SUPOSICOES.md](docs/SUPOSICOES.md).
