---
id: lacunas-e-pendencias
titulo: Lacunas e pendências
tipo: pendencias
status: publicado
versao_foton: "0.9"
atualizado_em: "2026-12-16"
fontes: []
relacionados: [seguranca, operacao-e-deploy, testes-e-validacao, decisoes]
tags: [pendencias, backlog, riscos]
---

# Lacunas e pendências

Lista viva. Quem resolve um item tira daqui e atualiza a nota correspondente.
**Dono** = quem precisa agir: G = Glaucio, D = desenvolvimento.

## Decisões em aberto (Glaucio)

| # | Pendência | Dono |
|---|---|---|
| 1 | Quem revisa os aprendizados dos bots, com que frequência, e se o pendente deve aparecer na busca (`FOTON_APRENDIZADO_EXIGE_REVISAO`) | G |
| 2 | Levar o código para a `main` (PR) ou manter um branch de deploy | G |
| 3 | Domínio público (ex.: `foton.<dominio-da-empresa>`) e data do deploy na HostGator | G |
| 4b | Formatos reais do OpenBot e do GrokBot para os adaptadores (onde ficam instruções, skills e MCP; recarga; como desligar a memória local) | G |
| 4c | Quem roda o atualizador diário no lado do bot (o próprio cliente lendo a URL ou um script `foton-sync`) | G |
| 4 | Ativar o backup da VPS no painel da HostGator | G |
| 5 | Levar o cache do modelo da WSL para a VPS (recomendado) ou criar um token de leitura do Hugging Face | G |
| 6 | Grok Bot suporta OAuth em MCP remoto? (OpenBot suporta, com registro dinâmico + aprovação) | G |
| 7 | Bots devem usar contas não-admin (admin grava em qualquer lugar)? | G |
| 8 | Renomear bot para agente também nas rotas, campos da API, URLs `/b/` e prefixo de token (v0.9 mudou só o rótulo; quebra as conexões existentes) | G |
| 9 | Python, embeddings locais e demais itens de `docs/SUPOSICOES.md` ainda sem confirmação explícita | G |

## Trabalho técnico

| # | Pendência | Onde |
|---|---|---|
| 10 | Tela de revisão de aprendizados no portal (aprovar/rejeitar hoje só na CLI) | `portal.py`, `portal_web/` |
| 16 | Conferir se a atribuição gravada existe na estrutura declarada | `servidor.py` |
| 17 | CI no GitHub rodando `pytest` | `.github/workflows/` |
| 18 | Medir qualidade da busca com perguntas reais (conjunto fora do Git) | `rag-teste/` (arquivos do projeto) |
| 19 | OCR para PDF escaneado; sincronização com Drive/OneDrive | `leitores.py`, `ingestao.py` |
| 20 | Skills por atribuição (catálogo) e medição de uso por bot (aba Custos) | portal e banco |
| 21 | Remendo de `build_metadata` do SDK `mcp`: revisar a cada atualização do SDK | `oauth.py` |
| 22 | Limites e bloqueios em memória: mover para o banco se um dia houver mais de um processo | `auth.py`, `portal.py` |
| 23 | Cópia do backup fora da VPS (hoje manual, por `scp`) | `deploy/backup.sh` |
| 24 | Montar a imagem num CI e levar a mesma imagem (`docker save`) para a VPS, em vez de montar lá | `.github/workflows/` |

## Validação ainda não registrada

- OpenBot concluindo o login real (Sign in → Autorizar acesso → `identidade`) depois da correção do
  re-registro (`c4af87d`). Registro, aprovação e ida ao consentimento já validados na WSL.
- Login no portal pelo navegador com a raiz do Caddy importada no Windows.
- Primeiras rotinas reais da equipe ingeridas (dependência crítica da proposta: cada pessoa
  escreve as suas rotinas no modelo).
