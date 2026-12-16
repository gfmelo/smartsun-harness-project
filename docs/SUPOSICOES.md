# Suposições da v0.1 (a confirmar)

Cada item foi uma escolha feita sem confirmação. Marque o que mudar.

1. **Linguagem e stack:** Python 3.11+, SDK oficial `mcp` 2.x, SQLite + sqlite-vec + FTS5.
   Sem banco externo (Postgres/Qdrant) para simplificar a operação na VPS.
2. **Embeddings locais em CPU** (fastembed, modelo multilingual MiniLM, 384 dimensões).
   Nada sai da VPS. Alternativa: API paga (OpenAI, Voyage) com qualidade maior.
3. **Transporte Streamable HTTP** em `/mcp` com **OAuth** (decidido pelo Glaucio em 13/dez):
   o agente entra com o login de uma pessoa, lê os cofres dela e grava só nas atribuições
   dela. Access de 10 min, refresh de 30 dias com rotação, clientes cadastrados pelo admin.
   Tokens fixos do `.env` ficam só como modo legado. Ver [OAUTH.md](OAUTH.md). Para internet, HTTPS via Caddy com domínio próprio.
4. **Hierarquia cofre > setor > atribuição** (paralelo Brainiac: cofre > squad > produto),
   lida das pastas `conhecimento/<cofre>/<setor>/<atribuição>/` ou do cabeçalho YAML.
   Ex.: administrativo > financeiro > contas-a-pagar. **Confirmado (13/dez):** Financeiro é um
   setor do cofre Administrativo, e as atribuições ficam ligadas ao setor.
   **Setores atuais (13/dez):** só Financeiro e Fiscal ("Processos" no levantamento).
   As atribuições de cada um foram confirmadas em 13/dez (ver `conhecimento/administrativo/*/_LEIA-ME.md`).
5. **Aprendizados dos agentes** entram como `pendente`, já aparecem na busca (marcados)
   e uma pessoa aprova/rejeita pela linha de comando. Configurável.
6. **Os agentes não ingerem documentos nem aprovam aprendizados**: isso é só pela CLI.
7. **Documentos da equipe** chegam como arquivos (md/docx/pdf/txt) numa pasta do servidor.
   Não há sincronização com Google Drive/OneDrive ainda.
8. **PDF escaneado** (imagem) não é lido; precisaria de OCR.
9. **Conteúdo da SmartSun fica fora do Git.** O repositório é público; a pasta
   `conhecimento/` só tem um LEIA-ME. Os documentos reais vão direto para a VPS.
10. **Limites por agente:** 120 requisições/minuto e 50 aprendizados/dia.
11. **Mais de 15 agentes:** um único processo atende; o gargalo esperado é o cálculo de
    embeddings na CPU, não o SQLite. Medir na VPS com `scripts/teste_carga.py`.
12. **Papéis:** admin (gerencia usuários e vê tudo) e membro. O primeiro usuário sem
    restrição vira admin; o sistema não deixa ficar sem admin ativo.
13. **Refresh de 30 dias** para agentes que rodam sem parar (o Brainiac limita a 8 h).
    Ajustável em `FOTON_OAUTH_REFRESH_DIAS`.
