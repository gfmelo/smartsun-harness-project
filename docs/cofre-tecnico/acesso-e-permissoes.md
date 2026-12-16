---
id: acesso-e-permissoes
titulo: Acesso e permissões
tipo: referencia
status: publicado
versao_foton: "0.9"
atualizado_em: "2026-12-16"
fontes: [src/foton/config.py, src/foton/base.py, src/foton/permissoes.py, src/foton/portal.py, src/foton/servidor.py, src/foton/oauth.py, deploy/estrutura.exemplo.yaml]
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
| `acesso` de cada usuário | o que a pessoa (e os agentes dela) lê e onde grava | no banco |

Chaves sempre normalizadas: minúsculas, sem acento, com hífen.

## Papéis

| Papel | O que pode |
|---|---|
| `admin` | vê todos os cofres (o `acesso` é ignorado), gerencia usuários, clientes OAuth, conexões e auditoria. Seus agentes gravam em qualquer lugar |
| `membro` | vê o que o `acesso` libera e usa só as áreas das suas permissões (abaixo) |

O primeiro usuário criado vira admin. O sistema não deixa remover, desativar ou
rebaixar o último admin ativo.

## Permissões por área (v0.9)

Pedido do Glaucio (16/dez/2026): fechar o gap de membro criando agente e ter uma flag por área do
sistema no cadastro do usuário. Ver [ADR 0013](decisoes/0013-permissoes-por-area.md).
O código está em `src/foton/permissoes.py`; a coluna é `usuarios.permissoes` (JSON).

| Chave | No portal | Padrão de membro |
|---|---|---|
| `mapa` | Mapa e busca (mapa, documentos, busca) | sim |
| `documentacao` | SKILL.md e documentação (abas Skills e Docs) | sim |
| `conexoes` | Conexões OAuth (consentimento, Minhas conexões e uso do token OAuth no MCP) | sim |
| `agentes_ver` | Ver agentes (os próprios, versões, propostas) | sim |
| `agentes_editar` | Editar agentes (cadastro, propor mudança, trocar/revogar URL dos próprios) | sim |
| `agentes_criar` | Criar agentes (portal e `submeter_agente` do MCP) | **não** |
| `agentes_aprovar` | Aprovar propostas de agentes (vê todos os agentes, decide propostas, reverte; aprovar agente aguardando também pede `agentes_criar`) | não |
| `revisao` | Revisar rotinas e aprendizados, só dentro do `acesso` de gravação da pessoa | não |
| `usuarios` | Usuários (lista, cria e edita) | não |
| `aplicativos` | Aplicativos OAuth e conexões de todos | não |
| `auditoria` | Registro de auditoria | não |
| `skills_padrao` | Ajustar as skills padrão | não |

Regras:

- `admin` tem todas, sempre; usuário desativado não tem nenhuma.
- `permissoes = NULL` quer dizer "padrão de membro". Bancos antigos ganham a coluna vazia, então
  os membros existentes perdem só `agentes_criar`.
- `agentes_editar`, `agentes_criar` e `agentes_aprovar` trazem `agentes_ver` junto.
- Cada rota do portal usa `exige(...)` em `portal.py`; o JavaScript só esconde o que a pessoa não usa.
- Sempre liberados com login: `/api/v1/eu`, sair e revogar a própria conexão.
- Quem tem `usuarios` sem ser admin não cria, edita nem promove admin; não dá permissão que não
  tem; não dá `acesso` fora do seu; e não edita (nem troca a senha de) quem tem mais que ele.
- Tirar `conexoes` faz o MCP recusar na hora os tokens OAuth da pessoa (`mcp.recusado` na auditoria).
- Tipo de agente `admin` e vínculo de aplicativo OAuth a agente continuam só com papel `admin`.

CLI: `foton usuario permissoes` lista as chaves; `foton usuario editar <email> --permissoes mapa,agentes_ver,agentes_criar`
(ou `--permissoes padrao`); `foton usuario listar` mostra as efetivas.

## Regra de leitura e gravação

Decisão do Glaucio (13/dez/2026): **o agente lê o cofre inteiro e grava só na atribuição
do usuário** (ver [ADR 0005](decisoes/0005-ler-cofre-inteiro-gravar-na-atribuicao.md)).

`acesso` é uma lista de `{cofre, setor?, atribuicao?}` ou `null` (tudo). Em `Agente.do_acesso`:

- **Leitura:** todos os cofres que aparecem na lista, inteiros.
- **Gravação:** só dentro de cada item. `{cofre}` libera o cofre inteiro;
  `{cofre, setor}` libera o setor; `{cofre, setor, atribuicao}` só aquela atribuição.
- Atribuição sem setor é recusada.

Exemplo: `acesso = [{cofre: administrativo, setor: financeiro, atribuicao: contas-a-pagar}]`
lê todo o Administrativo (Financeiro e Fiscal) e grava aprendizados só em Contas a pagar.

Pela CLI: `foton usuario criar <email> --nome ... --acesso administrativo/financeiro/contas-a-pagar`
(vários separados por vírgula). `foton usuario editar <email> --acesso todos` libera tudo.

## Agentes

| Tipo | Leitura | Gravação |
|---|---|---|
| OAuth | igual à pessoa, recalculado a cada chamada | atribuições da pessoa e só com o escopo `conhecimento:propor` |
| Legado (`FOTON_TOKENS`) | cofres listados no `.env` (ou todos) | qualquer lugar desses cofres |
| stdio local | tudo | tudo |

## Agentes cadastrados (v0.5)

Com `FOTON_MCP_ACESSO=agentes` (padrão) só agentes cadastrados no portal usam o MCP. O agente lê o que a
pessoa lê, **limitado aos nós escolhidos no cadastro**, e grava só na atribuição do cadastro.
Detalhes em [Catálogo de agentes](catalogo-de-agentes.md).

## Lacunas

- Não há verificação de que a atribuição gravada existe na estrutura declarada: um agente de admin
  pode gravar em um setor novo por engano.
- Tokens legados não têm restrição de gravação por atribuição.
