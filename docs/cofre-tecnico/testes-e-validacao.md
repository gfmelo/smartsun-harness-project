---
id: testes-e-validacao
titulo: Testes e validação
tipo: guia
status: publicado
versao_foton: "0.5"
atualizado_em: "2026-12-14"
fontes: [tests/test_deploy.py, tests/test_foton.py, tests/test_oauth.py, tests/test_portal.py, scripts/teste_carga.py, docs/VALIDACAO-LOCAL.md, tests/test_agentes.py]
relacionados: [operacao-e-deploy, seguranca]
tags: [testes, pytest, carga, validacao]
---

# Testes e validação

## Suíte automática

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q            # 68 testes, ~7 s, sem rede (embedder hash)
```

| Arquivo | Cobre |
|---|---|
| `tests/test_foton.py` (13) | trechos, ingestão incremental e remoção, cabeçalho YAML, troca de modelo recusada, ferramentas MCP, validação de aprendizado, filtros de hierarquia, tokens por cofre, limites por dia e por minuto, leituras em paralelo |
| `tests/test_oauth.py` (6) | metadados e 401, fluxo completo com escopo de gravação, negar, desativar, PKCE errado, cliente desconhecido, token legado, último admin, cliente com cadastro automático |
| `tests/test_deploy.py` (9) | registro OAuth fechado/aprovação/aberto, re-registro do OpenBot reaproveita o cliente, aprovar e recusar no portal, limite de aguardando, limpeza do banco, `diagnostico`, modelo offline sem cache, migração de banco da v0.3 |
| `tests/test_agentes.py` (8) | cadastro e URL (token não aparece nem no banco), manifesto com ETag e 304, pacote, consumo limitado ao acesso, MCP pela URL respeitando a seleção, MCP só para agentes (legado e token inventado recusados, pausar, trocar e revogar URL, dono desativado), propostas e aprovação, agente admin, OAuth vinculado, validação da definição e log sem token |
| `tests/test_portal.py` (17) | scrypt, cabeçalhos, login, logout, só JSON, mapa com estrutura declarada, busca, skill, bloqueio por tentativas, admin x membro, último admin, clientes OAuth, consentimento, revogação |

Regras ao mexer no código:

- Toda mudança de comportamento vem com teste. Mudança de esquema vem com teste que abre banco antigo.
- Ao falhar, rode só os testes que falharam (`pytest -q tests/test_oauth.py::test_x`) até corrigir;
  a suíte inteira de novo só no fim.
- Testes nunca usam dados reais da SmartSun nem baixam o modelo.

## Teste de carga

`scripts/teste_carga.py` simula N agentes (um token legado por agente), 4 buscas por aprendizado
gravado. Os aprendizados de teste têm título `[carga]` e precisam ser rejeitados depois
(ou use `--sem-gravar`). Meta: 15 agentes, 0 erros, p95 anotado.

## Validação manual (WSL ou VPS)

Checklist completo em [VALIDACAO-LOCAL.md](../VALIDACAO-LOCAL.md#checklist-da-validação):
saúde, login, mapa, busca, Claude Code por OAuth (`identidade`), gravação só na atribuição,
revogação derruba o agente, aprovar muda o status, carga com 15 agentes e backup.

Resultado de 13/dez/2026 na WSL: saúde, ingestão, busca, portal e carga OK
(0 erros, p50 152 ms, p95 345 ms). Itens ainda não registrados como feitos: revogação
derrubando o agente na WSL, backup na WSL.

## Lacunas

- Não há teste de interface (JavaScript do portal) nem de acessibilidade.
- Não há CI no GitHub: os testes rodam só localmente.
- Não há conjunto de perguntas para medir a qualidade da busca com o modelo real.

## Validação da v0.4.0 na WSL (13/dez/2026, commit `0f06d01`)

Mesmo compose e imagem da VPS, Caddy em `https://localhost`, `foton diagnostico` sem alertas.
Saúde pela porta 8000, pelo Caddy e pelo Windows; ingestão e busca ok; registro com aprovação
(aguardando → `unauthorized_client`, aprovado → consentimento, desativado → 400); backup sem `.env`
(108 KB) e restauração ok; cron instalado; `foton limpar` ok. Carga com modelo real, 15 agentes,
300 chamadas: 0 erros, p50 166 ms, p95 348 ms, máx. 527 ms, RAM ~738 MiB. Falta: login no portal
pelo navegador com a raiz do Caddy importada e conexão real do OpenBot pelo fluxo de aprovação.

Achado na validação com o OpenBot real (13/dez): ele registra um cliente novo a cada Sign in, então a
aprovação nunca valia para a tentativa seguinte. Corrigido reaproveitando o cliente equivalente (`3ee8c91` → próximo commit).
Também: um monitor chama `GET /health` a cada 30 s; virou apelido de `/saude`.
