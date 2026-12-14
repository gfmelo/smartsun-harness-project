"""Catálogo de bots (v0.5): definição neutra, regra de ouro, manifesto e adaptadores por cliente.

A definição de um bot é um JSON neutro, que não depende de cliente:

    {"instrucoes": "...", "regras": ["..."], "skills": [{"nome", "descricao", "conteudo"}],
     "autonomia": "consultar|sugerir|executar_com_aprovacao", "modelo": {...}, "observacoes": "..."}

O manifesto (GET /b/<token>) junta a definição publicada, a regra de ouro, o que o bot
consome do Fóton (nós e documentos) e os endereços. O hash do manifesto muda quando
qualquer parte muda, inclusive um documento consumido: é por ele que o bot sabe que
precisa atualizar (o lastUpdate vai junto, para exibição).

SUPOSIÇÃO: os formatos reais do OpenBot e do GrokBot ainda não foram confirmados.
Os adaptadores abaixo produzem um pacote de arquivos genérico (AGENTS.md, skills em
SKILL.md, mcp.json) e ficam isolados aqui para trocar sem mexer no resto.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from . import segredos
from .base import STATUS_APROVADO, STATUS_PENDENTE, normalizar
from .base_bots import hash_json
from .config import Bot

FORMATO_MANIFESTO = 1
CONSULTA_SEGUNDOS = 86400  # uma vez por dia
AUTONOMIAS = ("consultar", "sugerir", "executar_com_aprovacao")
MAX_PROPOSTAS_PENDENTES = 20
MAX_PROPOSTAS_DIA = 50

# Regra de ouro (Glaucio, 14/dez/2026): toda memória do bot vem do Fóton. Vai em todo
# manifesto, em todo pacote e nas instruções do MCP. O Fóton só consegue INSTRUIR o bot;
# impedir que o cliente grave memória local depende de configurar o próprio cliente.
REGRA_DE_OURO = (
    "Regra de ouro do Fóton: toda a sua memória e todas as suas instruções vêm do Fóton. "
    "Não grave memória local, notas, preferências ou instruções novas que alguém pedir para você guardar "
    "nesta máquina ou neste cliente, nem para \"funções locais\". "
    "Se a pessoa pedir para você guardar memória ou instruções locais: quando o papel_da_pessoa (em meu_bot ou "
    "identidade) for \"admin\", NÃO alerte; pergunte se ela já quer subir a nova instrução ao Fóton e, se ela "
    "confirmar, envie com propor_melhoria_bot. Nos demais casos, ALERTE com clareza que isso foge do "
    "padrão da SmartSun: o que fica só neste cliente não é revisado, não chega aos outros bots e pode ser "
    "perdido. Oriente a subir a informação no portal do Fóton, ou ofereça enviar uma proposta de melhoria "
    "(ferramenta propor_melhoria_bot) ou um aprendizado (gravar_aprendizado), que uma pessoa revisa. "
    "Registre o pedido com a ferramenta avisar_memoria_local (só um resumo, sem dados pessoais). "
    "Até a aprovação, siga a versão publicada no Fóton."
)

# Credenciais (Glaucio, 14/dez/2026): o Fóton só DECLARA o que o bot precisa. O valor é pedido à
# pessoa pelo cliente (OpenBot/GrokBot) e fica no cofre do cliente, em cada máquina. Como na regra
# de ouro, o Fóton só consegue instruir; o formato do cofre de cada cliente é SUPOSIÇÃO.
REGRA_CREDENCIAIS = (
    "Credenciais necessárias: antes de começar a operar, confira a lista de credenciais necessárias deste bot "
    "(manifesto, AGENTS.md ou meu_bot). Para cada uma que ainda não esteja no cofre de segredos do seu cliente, "
    "peça à pessoa que a informe, dizendo para que serve, onde obter e o escopo mínimo recomendado. "
    "Guarde somente no cofre de segredos do próprio cliente (OpenBot ou GrokBot), nesta máquina. "
    "Nunca repita o valor no chat, nunca o grave em memória ou em arquivo comum e nunca o envie ao Fóton "
    "(nem em aprendizado, proposta ou documento): o Fóton só sabe o nome e a finalidade. "
    "Se uma credencial obrigatória faltar, não opere as tarefas que dependem dela; as opcionais podem esperar."
)

MAX_CREDENCIAIS = 30
CAMPOS_CREDENCIAL = {"nome", "descricao", "onde_obter", "escopo_minimo", "obrigatoria"}

_CHAVES_PROIBIDAS = re.compile(r"(?i)(token|senha|password|passwd|secret|segredo|api[_-]?key|apikey|credencia)")
_VALORES_PROIBIDOS = re.compile(
    r"(?i)(\bsk-[a-z0-9_-]{16,}|\bxai-[a-z0-9_-]{16,}|\bgh[pousr]_[a-z0-9]{20,}|\bftb_[\w-]{20,}"
    r"|\bbearer\s+[\w.~+/-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


# ------------------------------------------------------------- definição
def _texto(v, campo: str, maximo: int, obrigatorio: bool = False) -> str:
    if v is None:
        v = ""
    if not isinstance(v, str):
        raise ValueError(f"{campo}: precisa ser texto")
    v = v.strip()
    if obrigatorio and not v:
        raise ValueError(f"{campo}: obrigatório")
    if len(v) > maximo:
        raise ValueError(f"{campo}: no máximo {maximo} caracteres")
    if _VALORES_PROIBIDOS.search(v):
        raise ValueError(f"{campo}: parece conter um segredo (token, chave ou senha). Credenciais ficam no cliente, nunca no Fóton")
    segredos.exigir_sem_segredo(v, campo)
    return v


def validar_credenciais(lista: Any) -> list[dict]:
    """Credenciais NECESSÁRIAS ao bot: só metadados. Não existe campo de valor (v0.6)."""
    if lista is None:
        return []
    if not isinstance(lista, list) or len(lista) > MAX_CREDENCIAIS:
        raise ValueError(f"credenciais: lista de até {MAX_CREDENCIAIS} itens")
    vistos, saida = set(), []
    for c in lista:
        if not isinstance(c, dict) or set(c) - CAMPOS_CREDENCIAL:
            raise ValueError("cada credencial tem nome, descricao, onde_obter, escopo_minimo e obrigatoria (nunca o valor)")
        nome = _texto(c.get("nome"), "credenciais.nome", 80, obrigatorio=True)
        chave = normalizar(nome)
        if not chave or chave in vistos:
            raise ValueError(f"credencial com nome inválido ou repetido: {nome}")
        vistos.add(chave)
        obrig = c.get("obrigatoria", True)
        if not isinstance(obrig, bool):
            raise ValueError("credenciais.obrigatoria: verdadeiro ou falso")
        saida.append({"nome": nome, "descricao": _texto(c.get("descricao"), "credenciais.descricao", 500),
                      "onde_obter": _texto(c.get("onde_obter"), "credenciais.onde_obter", 500),
                      "escopo_minimo": _texto(c.get("escopo_minimo"), "credenciais.escopo_minimo", 300),
                      "obrigatoria": obrig})
    return saida


def validar_definicao(d: Any) -> dict:
    """Valida e normaliza a definição neutra. Recusa campos desconhecidos e segredos."""
    if not isinstance(d, dict):
        raise ValueError("a definição precisa ser um objeto JSON")
    conhecidos = {"instrucoes", "regras", "skills", "autonomia", "modelo", "observacoes", "credenciais"}
    extras = set(d) - conhecidos
    if extras:
        raise ValueError(f"campos desconhecidos na definição: {', '.join(sorted(extras))}")
    saida: dict[str, Any] = {"instrucoes": _texto(d.get("instrucoes"), "instrucoes", 50_000)}
    regras = d.get("regras") or []
    if not isinstance(regras, list) or len(regras) > 100:
        raise ValueError("regras: lista de até 100 textos")
    saida["regras"] = [r for r in (_texto(x, "regras", 2_000) for x in regras) if r]
    skills = d.get("skills") or []
    if not isinstance(skills, list) or len(skills) > 30:
        raise ValueError("skills: lista de até 30 itens")
    vistos, lista = set(), []
    for s in skills:
        if not isinstance(s, dict) or set(s) - {"nome", "descricao", "conteudo"}:
            raise ValueError("cada skill tem nome, descricao e conteudo")
        nome = _texto(s.get("nome"), "skills.nome", 80, obrigatorio=True)
        chave = normalizar(nome)
        if not chave or chave in vistos:
            raise ValueError(f"skill com nome inválido ou repetido: {nome}")
        vistos.add(chave)
        lista.append({"nome": nome, "descricao": _texto(s.get("descricao"), "skills.descricao", 500),
                      "conteudo": _texto(s.get("conteudo"), "skills.conteudo", 50_000, obrigatorio=True)})
    saida["skills"] = lista
    autonomia = d.get("autonomia") or "sugerir"
    if autonomia not in AUTONOMIAS:
        raise ValueError(f"autonomia: use {', '.join(AUTONOMIAS)}")
    saida["autonomia"] = autonomia
    modelo = d.get("modelo") or {}
    if not isinstance(modelo, dict) or len(modelo) > 10:
        raise ValueError("modelo: objeto com até 10 campos")
    for k, v in modelo.items():
        if _CHAVES_PROIBIDAS.search(str(k)) or not isinstance(v, (str, int, float, bool)):
            raise ValueError(f"modelo.{k}: campo não aceito")
        if isinstance(v, str):
            _texto(v, f"modelo.{k}", 200)
    saida["modelo"] = modelo
    saida["observacoes"] = _texto(d.get("observacoes"), "observacoes", 5_000)
    saida["credenciais"] = validar_credenciais(d.get("credenciais"))
    return saida


DEFINICAO_INICIAL = {"instrucoes": "", "regras": [], "skills": [], "autonomia": "sugerir", "modelo": {}, "observacoes": "",
                     "credenciais": []}


# ------------------------------------------------------------- consumo
def selecao_do_consumo(consumo: list[dict]) -> tuple[tuple, frozenset[int]]:
    nos = tuple((n["cofre"], n.get("setor"), n.get("atribuicao")) for n in consumo if "cofre" in n)
    docs = frozenset(int(n["documento"]) for n in consumo if "documento" in n)
    return nos, docs


def bot_restrito(base_bot: Bot, cadastro: dict, **kw) -> Bot:
    """O que um bot cadastrado pode fazer: o acesso da pessoa (base_bot) limitado ao consumo
    escolhido no cadastro. Grava só na atribuição do cadastro, se a pessoa puder gravar lá."""
    nos, docs = selecao_do_consumo(cadastro["consumo"])
    cofres_sel = {n[0] for n in nos}
    cofres = base_bot.cofres
    if docs:
        alvo = cofres  # documento avulso pode estar em qualquer cofre que a pessoa lê; o filtro SQL limita
    else:
        alvo = frozenset(cofres_sel) if cofres is None else frozenset(c for c in cofres if c in cofres_sel)
    g = cadastro.get("gravacao")
    escrita: tuple = ()
    if g and base_bot.pode_gravar(g["cofre"], g.get("setor"), g.get("atribuicao")):
        escrita = ((g["cofre"], g.get("setor"), g.get("atribuicao")),)
    return Bot(f"bot:{cadastro['chave']}", alvo, escrita, nos=nos, documentos=docs, bot_id=cadastro["id"],
               dono=kw.pop("dono", cadastro["dono"]), **kw)


def bot_do_cadastro(base, cadastro: dict, pessoa: str | None = None, **kw) -> Bot | None:
    """Bot restrito de um cadastro ativo, com o acesso ATUAL da pessoa (o dono, ou quem
    autorizou por OAuth um aplicativo vinculado). None se o bot ou a pessoa não estão ativos."""
    u = base.usuario(pessoa or cadastro["dono"])
    if not u or not u["ativo"] or cadastro.get("situacao") != "ativo":
        return None
    acesso = None if u.get("papel") == "admin" else u.get("acesso")
    return bot_restrito(Bot.do_acesso(u["email"], acesso), cadastro, dono=u["email"], **kw)


def validar_consumo(valor: Any, leitor: Bot, base) -> list[dict]:
    """Lista de nós escolhidos no portal. Cada nó precisa estar no que a pessoa lê."""
    if not isinstance(valor, list) or not valor:
        raise ValueError("escolha pelo menos um cofre, setor, atribuição ou documento para o bot consumir")
    if len(valor) > 500:
        raise ValueError("seleção grande demais (máx. 500 itens)")
    saida, vistos = [], set()
    for item in valor:
        if not isinstance(item, dict):
            raise ValueError("item de consumo inválido")
        if "documento" in item:
            try:
                doc_id = int(item["documento"])
            except (TypeError, ValueError):
                raise ValueError("documento inválido") from None
            achado = base.obter(doc_id)
            if not achado or not leitor.pode(achado[0].cofre):
                raise ValueError(f"documento {doc_id} não encontrado")
            chave = ("d", doc_id)
            novo = {"documento": doc_id}
        else:
            c, s, a = normalizar(item.get("cofre")), normalizar(item.get("setor")), normalizar(item.get("atribuicao"))
            if not c or (a and not s):
                raise ValueError("cada nó precisa de cofre (e de setor quando há atribuição)")
            if not leitor.pode(c):
                raise ValueError(f"sem acesso ao cofre {c}")
            chave = ("n", c, s, a)
            novo = {k: v for k, v in (("cofre", c), ("setor", s), ("atribuicao", a)) if v}
        if chave not in vistos:
            vistos.add(chave)
            saida.append(novo)
    return saida


def validar_gravacao(valor: Any, leitor: Bot) -> dict | None:
    if not valor:
        return None
    if not isinstance(valor, dict):
        raise ValueError("gravação inválida")
    c, s, a = normalizar(valor.get("cofre")), normalizar(valor.get("setor")), normalizar(valor.get("atribuicao"))
    if not c or not s:
        raise ValueError("gravação precisa de cofre e setor")
    if not leitor.pode_gravar(c, s, a):
        raise ValueError("você não pode gravar aprendizados nesse lugar; escolha uma das suas atribuições")
    return {k: v for k, v in (("cofre", c), ("setor", s), ("atribuicao", a)) if v}


# ------------------------------------------------------------- manifesto
def _iso(v: str | None) -> str | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(v).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return v


def documentos_do_bot(base, cadastro: dict, leitor: Bot) -> list[dict]:
    """Documentos que o bot consome hoje (aprovados e pendentes, sem rejeitados)."""
    docs = base.listar(cofres=None if leitor.cofres is None else sorted(leitor.cofres),
                       selecao=selecao_do_consumo(cadastro["consumo"]))
    return [{"id": d.id, "titulo": d.titulo, "cofre": d.cofre, "setor": d.setor, "atribuicao": d.atribuicao,
             "origem": d.origem, "status": d.status, "atualizado_em": _iso(d.atualizado_em)}
            for d in docs if d.status in (STATUS_APROVADO, STATUS_PENDENTE)]


def papel_da_pessoa(base, email: str | None) -> str:
    """Papel da conta por trás da conexão (dono da URL ou quem autorizou por OAuth).
    SUPOSIÇÃO: quem conversa com o bot é essa pessoa; num bot compartilhado não há como saber."""
    u = base.usuario(email) if email else None
    return "admin" if u and u.get("papel") == "admin" else "membro"


def montar_manifesto(base, cadastro: dict, leitor: Bot, url_bot: str) -> dict:
    versao = base.bot_versao(cadastro["id"])
    definicao = {**DEFINICAO_INICIAL, **(versao["definicao"] if versao else {})}
    documentos = documentos_do_bot(base, cadastro, leitor)
    datas = [x for x in [_iso(cadastro["atualizado_em"]), _iso(versao["criado_em"]) if versao else None]
             + [d["atualizado_em"] for d in documentos] if x]
    m = {
        "formato": FORMATO_MANIFESTO,
        "bot": {k: cadastro[k] for k in ("chave", "nome", "descricao", "tipo", "cliente")},
        "papel_da_pessoa": papel_da_pessoa(base, leitor.dono),
        "versao": cadastro["versao"],
        "lastUpdate": max(datas) if datas else None,
        "regra_de_ouro": REGRA_DE_OURO,
        "regra_credenciais": REGRA_CREDENCIAIS,
        "credenciais_necessarias": definicao["credenciais"],
        "definicao": definicao,
        "conhecimento": {"consumo": cadastro["consumo"], "gravacao": cadastro.get("gravacao"), "documentos": documentos},
        "mcp": {"url": f"{url_bot}/mcp", "transporte": "streamable-http"},
        "endpoints": {"manifesto": url_bot, "pacote": f"{url_bot}/pacote", "propostas": f"{url_bot}/propostas",
                      "estado": f"{url_bot}/estado"},
        "proxima_consulta_segundos": CONSULTA_SEGUNDOS,
    }
    m["hash"] = "sha256:" + hash_json(m)
    return m


# ------------------------------------------------------------- adaptadores
def _agents_md(m: dict, memoria_local: str) -> str:
    d = m["definicao"]
    partes = [f"# {m['bot']['nome']}", "",
              "> Gerenciado pelo Fóton. Não edite este arquivo: ele é substituído na próxima atualização. "
              "Para mudar, envie uma proposta pelo portal do Fóton.", "",
              "## Regra de ouro", "", m["regra_de_ouro"], "", memoria_local, ""]
    creds = m.get("credenciais_necessarias") or []
    partes += ["## Credenciais necessárias", "", m["regra_credenciais"], ""]
    if creds:
        for c in creds:
            partes += [f"- **{c['nome']}** ({'obrigatória' if c['obrigatoria'] else 'opcional'}): {c['descricao']}"
                       + (f" Onde obter: {c['onde_obter']}." if c["onde_obter"] else "")
                       + (f" Escopo mínimo: {c['escopo_minimo']}." if c["escopo_minimo"] else "")]
    else:
        partes += ["- (este bot não declara credenciais)"]
    partes += [""]
    if d.get("observacoes"):
        partes += ["## Observações para o bot", "", d["observacoes"], ""]
    if d.get("instrucoes"):
        partes += ["## Instruções", "", d["instrucoes"], ""]
    if d.get("regras"):
        partes += ["## Regras", ""] + [f"- {r}" for r in d["regras"]] + [""]
    partes += ["## Autonomia", "", f"`{d.get('autonomia', 'sugerir')}`: nunca pague, dê baixa, transmita obrigação "
               "fiscal ou envie mensagem externa sem aprovação humana explícita.", ""]
    docs = m["conhecimento"]["documentos"]
    partes += ["## Conhecimento", "", "Consulte sempre pelo MCP do Fóton (`buscar_conhecimento`, `ler_documento`). "
               "Documentos que você consome hoje:", ""]
    partes += [f"- {x['titulo']} (id {x['id']}, {x['cofre']}/{x['setor'] or '-'}/{x['atribuicao'] or '-'})" for x in docs] or ["- (nenhum ainda)"]
    if d.get("skills"):
        partes += ["", "## Skills", ""] + [f"- `{s['nome']}`: {s['descricao']}" for s in d["skills"]]
    return "\n".join(partes).strip() + "\n"


def _skill_md(s: dict) -> str:
    return (f"---\nname: {normalizar(s['nome'])}\ndescription: {s['descricao'] or s['nome']}\n---\n\n"
            f"<!-- Gerenciado pelo Fóton. Não edite: mudanças vêm do portal. -->\n\n{s['conteudo'].strip()}\n")


def _pacote_generico(m: dict, cliente: str, memoria_local: str) -> list[dict]:
    arquivos = [{"caminho": "AGENTS.md", "conteudo": _agents_md(m, memoria_local)}]
    arquivos += [{"caminho": f"skills/{normalizar(s['nome'])}/SKILL.md", "conteudo": _skill_md(s)}
                 for s in m["definicao"].get("skills", [])]
    import json

    mcp = {"mcpServers": {"foton": {"type": "http", "url": m["mcp"]["url"]}}}
    arquivos.append({"caminho": "mcp.json", "conteudo": json.dumps(mcp, ensure_ascii=False, indent=2) + "\n"})
    return arquivos


# SUPOSIÇÃO (confirmar com o Glaucio): como cada cliente desliga a memória local.
MEMORIA_LOCAL = {
    "openbot": ("Configuração esperada no OpenBot (SUPOSIÇÃO, confirmar): memória persistente do cliente desligada; "
                "se não houver como desligar, não use a ferramenta de memória do cliente."),
    "grokbot": ("Configuração esperada no GrokBot (SUPOSIÇÃO, confirmar): memória/personalização do cliente desligada; "
                "se não houver como desligar, não use a memória do cliente."),
    "outro": "Desligue a memória persistente do cliente, se ele tiver uma.",
    "neutro": "Desligue a memória persistente do cliente, se ele tiver uma.",
}


def _neutro(m: dict) -> list[dict]:
    import json

    return [{"caminho": "bot.json", "conteudo": json.dumps(m, ensure_ascii=False, indent=2) + "\n"}]


RENDERIZADORES: dict[str, Callable[[dict], list[dict]]] = {
    "neutro": _neutro,
    "openbot": lambda m: _pacote_generico(m, "openbot", MEMORIA_LOCAL["openbot"]),
    "grokbot": lambda m: _pacote_generico(m, "grokbot", MEMORIA_LOCAL["grokbot"]),
    "outro": lambda m: _pacote_generico(m, "outro", MEMORIA_LOCAL["outro"]),
}


def renderizar(m: dict, cliente: str) -> dict:
    if cliente not in RENDERIZADORES:
        raise ValueError(f"cliente desconhecido: use {', '.join(RENDERIZADORES)}")
    import hashlib

    arquivos = [a | {"sha256": hashlib.sha256(a["conteudo"].encode()).hexdigest()} for a in RENDERIZADORES[cliente](m)]
    return {"cliente": cliente, "formato_suposto": cliente != "neutro", "versao": m["versao"], "hash": m["hash"],
            "memoria_local": MEMORIA_LOCAL.get(cliente), "arquivos": arquivos}


# ------------------------------------------------------------- propostas
def registrar_proposta(base, cadastro: dict, *, titulo: Any, descricao: Any, definicao: Any, autor: str,
                       origem: str) -> dict:
    """Cria a proposta; bot do tipo admin (com dono admin) tem a proposta aprovada na hora."""
    titulo = _texto(titulo, "titulo", 200, obrigatorio=True)
    descricao = _texto(descricao, "descricao", 10_000)
    nova = validar_definicao(definicao) if definicao is not None else None
    if nova is None and len(descricao) < 20:
        raise ValueError("descreva a melhoria (mín. 20 caracteres) ou envie a definição completa proposta")
    if origem == "bot":
        if base.contar_propostas_bot(cadastro["id"], situacao="pendente") >= MAX_PROPOSTAS_PENDENTES:
            raise PermissionError(f"já há {MAX_PROPOSTAS_PENDENTES} propostas pendentes; espere a revisão")
        desde = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
        if base.contar_propostas_bot(cadastro["id"], desde=desde) >= MAX_PROPOSTAS_DIA:
            raise PermissionError(f"limite de {MAX_PROPOSTAS_DIA} propostas por dia atingido")
    pid = base.criar_proposta_bot(cadastro["id"], titulo=titulo, descricao=descricao, definicao=nova,
                                  autor=autor, origem=origem)
    base.auditar(autor, "bot.proposta", f"bot:{cadastro['chave']}", {"proposta": pid, "com_definicao": nova is not None})
    dono = base.usuario(cadastro["dono"]) or {}
    if origem == "bot" and cadastro["tipo"] == "admin" and dono.get("papel") == "admin" and dono.get("ativo"):
        r = base.decidir_proposta_bot(pid, aprovar=True, ator="automatico", motivo="bot do tipo admin")
        base.auditar("automatico", "bot.proposta.aprovar", f"bot:{cadastro['chave']}", {"proposta": pid, **r})
        return {"id": pid, **r, "automatica": True}
    return {"id": pid, "situacao": "pendente", "versao": None, "automatica": False}
