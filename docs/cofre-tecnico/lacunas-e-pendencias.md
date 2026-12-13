---
id: lacunas-e-pendencias
titulo: Lacunas e pendências
tipo: pendencias
status: publicado
versao_foton: "0.3"
atualizado_em: "2026-12-13"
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
| 4 | Ativar o backup da VPS no painel da HostGator | G |
| 5 | Token de leitura do Hugging Face para a VPS (ou copiar o cache do modelo) | G |
| 6 | Open Bot e Grok Bot suportam OAuth em MCP remoto? Se não, ficam no modo legado | G |
| 7 | Bots devem usar contas não-admin (admin grava em qualquer lugar)? | G |
| 8 | Nomes dos agentes (Lúmen, Prisma, Zênite) e conteúdo das abas Agentes e Custos | G |
| 9 | Python, embeddings locais e demais itens de `docs/SUPOSICOES.md` ainda sem confirmação explícita | G |

## Trabalho técnico

| # | Pendência | Onde |
|---|---|---|
| 10 | Tela de revisão de aprendizados no portal (aprovar/rejeitar hoje só na CLI) | `portal.py`, `portal_web/` |
| 11 | Versão do pacote ainda `0.2.0` com portal e OAuth (v0.3) | `pyproject.toml`, `src/foton/__init__.py` |
| 12 | Limpeza periódica de `oauth_tokens` expirados/revogados e da `auditoria` antiga | `base.py` |
| 13 | `docs/DEPLOY.md` passo 4 ainda ensina tokens fixos para os bots; trocar por `foton cliente criar` | `docs/DEPLOY.md` |
| 14 | `docs/PORTAL.md` fala em "menu da engrenagem"; hoje é "Conta ▾" | `docs/PORTAL.md` |
| 15 | `backup.sh` inclui o `.env` (segredos) no arquivo de backup; documentar ou separar | `deploy/backup.sh` |
| 16 | Conferir se a atribuição gravada existe na estrutura declarada | `servidor.py` |
| 17 | CI no GitHub rodando `pytest` | `.github/workflows/` |
| 18 | Medir qualidade da busca com perguntas reais (conjunto fora do Git) | `rag-teste/` (arquivos do projeto) |
| 19 | OCR para PDF escaneado; sincronização com Drive/OneDrive | `leitores.py`, `ingestao.py` |
| 20 | Skills por atribuição (catálogo) e medição de uso por bot (aba Custos) | portal e banco |
| 21 | Remendo de `build_metadata` do SDK `mcp`: revisar a cada atualização do SDK | `oauth.py` |
| 22 | Limites e bloqueios em memória: mover para o banco se um dia houver mais de um processo | `auth.py`, `portal.py` |

## Validação ainda não registrada

- Revogar a conexão derruba o bot (na WSL).
- `deploy/backup.sh` gerando arquivo e uma restauração de teste.
- Primeiras rotinas reais da equipe ingeridas (dependência crítica da proposta: cada pessoa
  escreve as suas rotinas no modelo).
