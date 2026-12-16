---
id: busca-e-ingestao
titulo: Busca e ingestão (RAG)
tipo: fluxo
status: publicado
versao_foton: "0.4"
atualizado_em: "2026-12-13"
fontes: [src/foton/ingestao.py, src/foton/leitores.py, src/foton/trechos.py, src/foton/embeddings.py, src/foton/base.py]
relacionados: [modelo-de-dados, ferramentas-mcp, acesso-e-permissoes]
tags: [rag, embeddings, fts5, sqlite-vec, ingestao]
---

# Busca e ingestão (RAG)

## Ingestão: `foton ingerir <pasta>`

1. Percorre a pasta (`ingerir_pasta`). Aceita `.md`, `.markdown`, `.txt`, `.pdf` (com texto) e `.docx`.
   Ignora arquivos que começam com `.`, `~$` ou `_` (modelos e LEIA-MEs).
2. **Hierarquia pelas pastas:** `<cofre>/<setor>/<atribuição>/arquivo`. Níveis que faltam ficam vazios;
   arquivo solto na raiz vai para `FOTON_COFRE_PADRAO`.
3. **Cabeçalho YAML** (`--- ... ---`, modelo de rotina) vale mais que as pastas: `cofre`, `setor`,
   `atribuicao` (ou `atribuição`), `titulo`, `palavras_chave` (vira `tags`).
4. Título: `titulo` do cabeçalho, senão o primeiro `# ` do texto, senão o nome do arquivo.
5. Arquivo com o mesmo hash é pulado. Arquivo que sumiu da pasta é removido da base
   (exceto com `--manter-ausentes`). Um arquivo com erro não interrompe os outros.
6. DOCX: estilos "Heading N"/"Título N" viram `#`; tabelas viram linhas `a | b | c`.
   PDF escaneado não tem texto e é reportado como erro.

Os nomes de cofre, setor e atribuição são normalizados por `normalizar()`:
minúsculas, sem acento, hífen no lugar de espaços (`Contas a Pagar` → `contas-a-pagar`).

## Trechos (`trechos.dividir`)

- Divide pelos títulos Markdown; cada trecho guarda `secao` com o caminho de títulos
  (ex.: `Conciliação > Exceções`).
- Seções longas são quebradas por parágrafo em até `FOTON_TAMANHO_TRECHO` (1200 caracteres)
  com `FOTON_SOBREPOSICAO` (200) de sobreposição.
- O texto indexado no vetor é `secao + "\n" + texto`.

## Embeddings

- Produção: `FastEmbedder` com `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
  (384 dimensões, CPU, ONNX). Baixado do Hugging Face na primeira execução para
  `/dados/cache/fastembed`. Anônimo pode dar HTTP 429: use `HF_TOKEN` ou copie o cache. O `FastEmbedder` tenta o cache
  primeiro (`local_files_only=True`) e só baixa se faltar; `FOTON_MODELO_OFFLINE=true` proíbe o download.
- Testes: `FOTON_MODELO_EMBEDDINGS=hash` usa `HashEmbedder` (determinístico, sem rede, sem significado).

## Busca híbrida (`Base.buscar`)

1. Vetor da pergunta → `trechos_vec MATCH` com `k` candidatos, já filtrando por `cofre`.
2. FTS5 com os termos de mais de 2 letras unidos por `OR`, filtrando cofre, setor,
   atribuição, origem e status no SQL.
3. Junta os dois rankings com **Reciprocal Rank Fusion** (`k = 60`).
4. Filtra de novo pelos critérios e devolve até `limite` trechos com `pontuacao`.

Candidatos: `max(limite × 5, 30)`, ou `limite × 10` quando há filtro de setor,
atribuição, origem ou status (o filtro vetorial só conhece o cofre).

`cofres=None` busca em tudo (CLI, admin); lista vazia não busca em nada.

## Aprendizados dos agentes

Gravados por `gravar_aprendizado` como documento `origem=aprendizado`, `status=pendente`,
caminho `<cofre>/aprendizados/<carimbo>-<slug>`. Aparecem na busca marcados como
pendentes, a menos que `FOTON_APRENDIZADO_EXIGE_REVISAO=true`. Uma pessoa aprova
ou rejeita com `foton aprovar|rejeitar <id>`. Rejeitados somem da busca, da leitura e da listagem.

Como os aprendizados não têm arquivo, `foton ingerir` nunca os remove
(a remoção de ausentes só olha `origem=documento`).

## Lacunas

- Sem OCR para PDF escaneado.
- Sem sincronização com Google Drive ou OneDrive: os arquivos chegam por cópia para a VPS.
- Qualidade da busca ainda não foi medida com perguntas reais (há um rascunho de
  conjunto de perguntas fora do Git, em `rag-teste/`).
