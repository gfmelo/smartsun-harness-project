---
id: acesso-e-permissoes
titulo: Acesso e permissões
tipo: referencia
status: publicado
versao_foton: "0.3"
atualizado_em: "2026-12-13"
fontes: [src/foton/config.py, src/foton/base.py, src/foton/portal.py, src/foton/servidor.py, deploy/estrutura.exemplo.yaml]
relacionados: [ferramentas-mcp, fluxo-oauth, portal-web, glossario]
tags: [acesso, permissoes, hierarquia, papeis]
---

# Acesso e permissões

## Hierarquia: cofre > setor > atribuição

Paralelo com o Brainiac da Softcom: cofre = cofre, setor = squad, atribuição = produto
(ver [ADR 0003](decisoes/0003-hierarquia-cofre-setor-atribuicao.md)).

```
administrativo                    cofre (único ativo hoje)
  financeiro                      setor
    contas-a-pagar | conciliacao-bancaria | usinas | custos-fixos
  fiscal                          setor ("Processos" no levantamento)
    recebimento-de-documentos | entrada-de-notas | escrituracao-sped
comercial, diretoria              cofres previstos ("em breve" no portal)
```

A hierarquia existe em três lugares, que precisam concordar:

| Onde | Para quê | No Git? |
|---|---|---|
| Pastas de `conhecimento/<cofre>/<setor>/<atribuição>/` (ou cabeçalho YAML) | onde cada documento é classificado na ingestão | só os `_LEIA-ME.md` |
| `FOTON_ESTRUTURA` (YAML na VPS, `dados/estrutura.yaml`) | nós do mapa antes de existir documento e nomes de exibição com acento; relido quando o arquivo muda | não; modelo em `deploy/estrutura.exemplo.yaml` |
| `acesso` de cada usuário | o que a pessoa (e os bots dela) lê e onde grava | no banco |

Chaves sempre normalizadas: minúsculas, sem acento, com hífen.

## Papéis

| Papel | O que pode |
|---|---|
| `admin` | vê todos os cofres (o `acesso` é ignorado), gerencia usuários, clientes OAuth, conexões e auditoria. Seus bots gravam em qualquer lugar |
| `membro` | vê o que o `acesso` libera; gerencia só as próprias conexões |

O primeiro usuário criado vira admin. O sistema não deixa remover, desativar ou
rebaixar o último admin ativo.

## Regra de leitura e gravação

Decisão do Glaucio (13/dez/2026): **o agente lê o cofre inteiro e grava só na atribuição
do usuário** (ver [ADR 0005](decisoes/0005-ler-cofre-inteiro-gravar-na-atribuicao.md)).

`acesso` é uma lista de `{cofre, setor?, atribuicao?}` ou `null` (tudo). Em `Bot.do_acesso`:

- **Leitura:** todos os cofres que aparecem na lista, inteiros.
- **Gravação:** só dentro de cada item. `{cofre}` libera o cofre inteiro;
  `{cofre, setor}` libera o setor; `{cofre, setor, atribuicao}` só aquela atribuição.
- Atribuição sem setor é recusada.

Exemplo: `acesso = [{cofre: administrativo, setor: financeiro, atribuicao: contas-a-pagar}]`
lê todo o Administrativo (Financeiro e Fiscal) e grava aprendizados só em Contas a pagar.

Pela CLI: `foton usuario criar <email> --nome ... --acesso administrativo/financeiro/contas-a-pagar`
(vários separados por vírgula). `foton usuario editar <email> --acesso todos` libera tudo.

## Bots

| Tipo | Leitura | Gravação |
|---|---|---|
| OAuth | igual à pessoa, recalculado a cada chamada | atribuições da pessoa e só com o escopo `conhecimento:propor` |
| Legado (`FOTON_TOKENS`) | cofres listados no `.env` (ou todos) | qualquer lugar desses cofres |
| stdio local | tudo | tudo |

## Bots cadastrados (v0.5)

Com `FOTON_MCP_ACESSO=bots` (padrão) só bots cadastrados no portal usam o MCP. O bot lê o que a
pessoa lê, **limitado aos nós escolhidos no cadastro**, e grava só na atribuição do cadastro.
Detalhes em [Catálogo de bots](catalogo-de-bots.md).

## Lacunas

- Não há verificação de que a atribuição gravada existe na estrutura declarada: um bot de admin
  pode gravar em um setor novo por engano.
- Tokens legados não têm restrição de gravação por atribuição.
