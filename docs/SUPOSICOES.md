# Suposições da v0.1 (a confirmar)

Cada item foi uma escolha feita sem confirmação. Marque o que mudar.

1. **Linguagem e stack:** Python 3.11+, SDK oficial `mcp` 2.x, SQLite + sqlite-vec + FTS5.
   Sem banco externo (Postgres/Qdrant) para simplificar a operação na VPS.
2. **Embeddings locais em CPU** (fastembed, modelo multilingual MiniLM, 384 dimensões).
   Nada sai da VPS. Alternativa: API paga (OpenAI, Voyage) com qualidade maior.
3. **Transporte Streamable HTTP** em `/mcp`, com um token fixo por bot, que define
   os cofres que ele acessa. Sem OAuth nesta versão (o Brainiac usa OAuth com login
   individual; dá para evoluir para isso quando houver pessoas, não só bots, conectando). Para internet, HTTPS via Caddy com domínio próprio.
4. **Hierarquia cofre > setor > atribuição** (paralelo Brainiac: cofre > squad > produto),
   lida das pastas `conhecimento/<cofre>/<setor>/<atribuição>/` ou do cabeçalho YAML.
   Ex.: administrativo > financeiro > contas-a-pagar. **Confirmado (13/dez):** Financeiro é um
   setor do cofre Administrativo, e as atribuições ficam ligadas ao setor.
   **Setores atuais (13/dez):** só Financeiro e Fiscal ("Processos" no levantamento).
   As atribuições de cada um foram confirmadas em 13/dez (ver `conhecimento/administrativo/*/_LEIA-ME.md`).
5. **Aprendizados dos bots** entram como `pendente`, já aparecem na busca (marcados)
   e uma pessoa aprova/rejeita pela linha de comando. Configurável.
6. **Os bots não ingerem documentos nem aprovam aprendizados**: isso é só pela CLI.
7. **Documentos da equipe** chegam como arquivos (md/docx/pdf/txt) numa pasta do servidor.
   Não há sincronização com Google Drive/OneDrive ainda.
8. **PDF escaneado** (imagem) não é lido; precisaria de OCR.
9. **Conteúdo da SmartSun fica fora do Git.** O repositório é público; a pasta
   `conhecimento/` só tem um LEIA-ME. Os documentos reais vão direto para a VPS.
10. **Limites por bot:** 120 requisições/minuto e 50 aprendizados/dia.
11. **Mais de 15 bots:** um único processo atende; o gargalo esperado é o cálculo de
    embeddings na CPU, não o SQLite. Medir na VPS com `scripts/teste_carga.py`.
