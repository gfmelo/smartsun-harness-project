"""Catálogo de bots (v0.5): cadastro no portal, URL do bot, manifesto, MCP só para bots
cadastrados, seleção de nós, propostas e regra de ouro."""

import json
import logging
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from foton.api_bots import esconder_token
from foton.base import Base
from foton.catalogo import REGRA_DE_OURO, validar_definicao
from foton.config import Config, ler_tokens
from foton.embeddings import HashEmbedder
from foton.permissoes import PADRAO_MEMBRO
from foton.portal import hash_senha
from foton.servidor import criar_app_http
from foton.trechos import dividir


@pytest.fixture
def ambiente(tmp_path: Path):
    base = Base(tmp_path / "b.db", HashEmbedder())
    docs = {}
    for caminho, titulo, cofre, setor, atr, texto in [
        ("a.md", "Contas a pagar diário", "administrativo", "financeiro", "contas-a-pagar",
         "Pagar boletos autorizados no Bradesco e dar baixa no Omie."),
        ("b.md", "Conciliação bancária", "administrativo", "financeiro", "conciliacao-bancaria",
         "Conciliar extrato do Bradesco com lançamentos do Omie toda manhã."),
        ("c.md", "Entrada de notas", "administrativo", "fiscal", "entrada-de-notas",
         "Lançar notas fiscais de entrada recebidas por e-mail no Omie."),
        ("d.md", "Proposta padrão", "comercial", "vendas", "propostas", "Modelo de proposta comercial do Bradesco."),
    ]:
        md = f"# {titulo}\n\n{texto}"
        docs[titulo], _ = base.salvar_documento(caminho=caminho, titulo=titulo, conteudo=md, trechos=dividir(md),
                                                cofre=cofre, setor=setor, atribuicao=atr)
    base.salvar_usuario("adm@exemplo.com", "Adm", hash_senha("senha-admin-123"), papel="admin")
    # v0.9: membro só cria bot com a permissão "bots_criar" dada pelo admin (a Ana recebeu)
    base.salvar_usuario("ana@exemplo.com", "Ana", hash_senha("senha-forte-123"),
                        acesso=["administrativo/financeiro/contas-a-pagar"],
                        permissoes=[*PADRAO_MEMBRO, "bots_criar"])
    config = Config(modelo_embeddings="hash", url_publica="https://foton.teste", hosts_permitidos=["foton.teste"],
                    tokens=ler_tokens("legado:tok-legado"))
    with TestClient(criar_app_http(config, base), base_url="https://foton.teste") as cliente:
        yield cliente, base, docs


def _entrar(cliente, email="ana@exemplo.com", senha="senha-forte-123"):
    assert cliente.post("/api/v1/sessao", json={"email": email, "senha": senha}).status_code == 200


def _sair(cliente):
    cliente.delete("/api/v1/sessao")


DEF = {"instrucoes": "Você apoia o contas a pagar.", "regras": ["Nunca pagar sem aprovação."],
       "skills": [{"nome": "Conferir boletos", "descricao": "Como conferir", "conteudo": "Passo 1: abrir o Bradesco."}]}


def _criar_bot(cliente, **extra):
    corpo = {"nome": "Assistente CP", "cliente": "openbot",
             "consumo": [{"cofre": "administrativo", "setor": "financeiro", "atribuicao": "contas-a-pagar"}],
             "gravacao": {"cofre": "administrativo", "setor": "financeiro", "atribuicao": "contas-a-pagar"},
             "definicao": DEF} | extra
    r = cliente.post("/api/v1/bots", json=corpo)
    assert r.status_code == 201, r.text
    return r.json()


def _caminho(url):
    return url.removeprefix("https://foton.teste")


def _mcp(cliente, caminho, metodo, params=None, sessao=None, token=None):
    h = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
         "MCP-Protocol-Version": "2025-06-18"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    if sessao:
        h["mcp-session-id"] = sessao
    return cliente.post(caminho, json={"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params or {}}, headers=h)


def _ferramenta(cliente, caminho, nome, args, token=None):
    r = _mcp(cliente, caminho, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                               "clientInfo": {"name": "t", "version": "1"}}, token=token)
    assert r.status_code == 200, r.text
    sessao = r.headers.get("mcp-session-id")
    _mcp(cliente, caminho, "notifications/initialized", sessao=sessao, token=token)
    r = _mcp(cliente, caminho, "tools/call", {"name": nome, "arguments": args}, sessao, token=token)
    assert r.status_code == 200, r.text
    linha = next(l for l in r.text.splitlines() if l.startswith("data:")) if "data:" in r.text else r.text
    return json.loads(linha.removeprefix("data:").strip())["result"]


def _conteudo(res):
    if res.get("structuredContent") is not None:
        sc = res["structuredContent"]
        return sc.get("result", sc)
    return json.loads(res["content"][0]["text"])


def test_cadastro_url_e_manifesto(ambiente):
    cliente, base, docs = ambiente
    _entrar(cliente)
    bot = _criar_bot(cliente)
    url = bot["url"]
    assert url.startswith("https://foton.teste/b/ftb_") and len(url) > 50
    # a URL só aparece no cadastro: a listagem e o detalhe não mostram o token
    lista = cliente.get("/api/v1/bots").json()
    assert lista[0]["nome"] == "Assistente CP" and "url" not in lista[0]
    assert url.split("/b/")[1] not in json.dumps(cliente.get(f"/api/v1/bots/{bot['id']}").json())
    # o banco guarda só o hash
    assert url.split("/b/")[1] not in json.dumps(base.bots())

    r = cliente.get(_caminho(url))
    assert r.status_code == 200
    m = r.json()
    assert m["regra_de_ouro"] == REGRA_DE_OURO and m["versao"] == 1 and m["hash"].startswith("sha256:")
    assert m["papel_da_pessoa"] == "membro"
    assert [d["titulo"] for d in m["conhecimento"]["documentos"]] == ["Contas a pagar diário"]
    assert m["definicao"]["skills"][0]["nome"] == "Conferir boletos"
    assert m["mcp"]["url"] == url + "/mcp" and m["lastUpdate"]
    # nada mudou: 304
    r2 = cliente.get(_caminho(url), headers={"If-None-Match": r.headers["etag"]})
    assert r2.status_code == 304
    # documento novo na atribuição consumida muda o hash
    md = "# Exceção de feriado\n\nNo feriado o pagamento vai para o dia útil seguinte."
    base.salvar_documento(caminho="e.md", titulo="Exceção de feriado", conteudo=md, trechos=dividir(md),
                          cofre="administrativo", setor="financeiro", atribuicao="contas-a-pagar")
    assert cliente.get(_caminho(url), headers={"If-None-Match": r.headers["etag"]}).status_code == 200

    pac = cliente.get(_caminho(url) + "/pacote").json()
    agents = next(a for a in pac["arquivos"] if a["caminho"] == "AGENTS.md")["conteudo"]
    assert "Regra de ouro" in agents and "Nunca pagar sem aprovação" in agents and pac["formato_suposto"]
    assert any(a["caminho"] == "skills/conferir-boletos/SKILL.md" for a in pac["arquivos"])
    assert cliente.get(_caminho(url) + "/pacote?cliente=xpto").status_code == 400


def test_consumo_limitado_ao_acesso_e_tipo_admin(ambiente):
    cliente, _, _ = ambiente
    _entrar(cliente)
    r = cliente.post("/api/v1/bots", json={"nome": "Intruso", "consumo": [{"cofre": "comercial"}]})
    assert r.status_code == 400 and "comercial" in r.json()["erro"]
    r = cliente.post("/api/v1/bots", json={"nome": "Sem nada", "consumo": []})
    assert r.status_code == 400
    r = cliente.post("/api/v1/bots", json={"nome": "Grava fora", "consumo": [{"cofre": "administrativo"}],
                                           "gravacao": {"cofre": "administrativo", "setor": "fiscal"}})
    assert r.status_code == 400
    r = cliente.post("/api/v1/bots", json={"nome": "Chefe", "tipo": "admin", "consumo": [{"cofre": "administrativo"}]})
    assert r.status_code == 403
    r = cliente.post("/api/v1/bots", json={"nome": "Com segredo", "consumo": [{"cofre": "administrativo"}],
                                           "definicao": {"instrucoes": "use a chave sk-abcdefghijklmnopqrstuvwxyz"}})
    assert r.status_code == 400 and "segredo" in r.json()["erro"]
    # seletor de nós: só o que a pessoa lê (cofre inteiro), com documentos
    arvore = cliente.get("/api/v1/nos").json()
    assert [c["cofre"] for c in arvore] == ["administrativo"]
    titulos = {d["titulo"] for c in arvore for s in c["setores"] for a in s["atribuicoes"] for d in a["documentos"]}
    assert {"Contas a pagar diário", "Entrada de notas"} <= titulos and "Proposta padrão" not in titulos


def test_mcp_pela_url_respeita_selecao(ambiente):
    cliente, base, docs = ambiente
    _entrar(cliente)
    url = _criar_bot(cliente, consumo=[{"cofre": "administrativo", "setor": "financeiro", "atribuicao": "contas-a-pagar"},
                                       {"documento": docs["Entrada de notas"]}])["url"]
    mcp = _caminho(url) + "/mcp"
    res = _conteudo(_ferramenta(cliente, mcp, "buscar_conhecimento", {"pergunta": "Bradesco Omie", "limite": 10}))
    titulos = {r["titulo"] for r in res}
    assert titulos and titulos <= {"Contas a pagar diário", "Entrada de notas"}
    lista = {d["titulo"] for d in _conteudo(_ferramenta(cliente, mcp, "listar_documentos", {}))}
    assert lista == {"Contas a pagar diário", "Entrada de notas"}
    erro = _ferramenta(cliente, mcp, "ler_documento", {"documento_id": docs["Conciliação bancária"]})
    assert erro.get("isError")
    ok = _ferramenta(cliente, mcp, "ler_documento", {"documento_id": docs["Entrada de notas"]})
    assert not ok.get("isError")
    eu = _conteudo(_ferramenta(cliente, mcp, "meu_bot", {}))
    assert eu["regra_de_ouro"] == REGRA_DE_OURO and eu["papel_da_pessoa"] == "membro" and eu["versao"] == 1
    # grava só na atribuição do cadastro
    ok = _ferramenta(cliente, mcp, "gravar_aprendizado", {"titulo": "Feriado", "conteudo": "No feriado, pagar no dia útil seguinte.",
                                                         "setor": "financeiro", "atribuicao": "contas-a-pagar"})
    assert not ok.get("isError")
    fora = _ferramenta(cliente, mcp, "gravar_aprendizado", {"titulo": "Fiscal", "conteudo": "Uma regra fiscal nova qualquer aqui.",
                                                           "setor": "fiscal", "atribuicao": "entrada-de-notas"})
    fora = _conteudo(fora)
    assert fora["ok"] is False and "contas-a-pagar" in fora["erro"] and fora["o_que_fazer"]
    aviso = _conteudo(_ferramenta(cliente, mcp, "avisar_memoria_local", {"resumo": "Pediu para lembrar do fornecedor X"}))
    assert aviso["registrado"]
    assert any(a["acao"] == "bot.memoria_local" for a in base.auditoria())


def test_mcp_so_para_bots_cadastrados(ambiente):
    cliente, base, _ = ambiente
    # token legado e token inventado: recusados no modo padrão (bots)
    r = _mcp(cliente, "/mcp", "initialize", {}, token="tok-legado")
    assert r.status_code == 401
    r = _mcp(cliente, "/b/ftb_" + "x" * 43 + "/mcp", "initialize", {})
    assert r.status_code == 404 and "Gerar URL nova" in r.json()["erro"] and "www-authenticate" not in r.headers
    # o token do bot também vale como Bearer em /mcp
    _entrar(cliente)
    url = _criar_bot(cliente)["url"]
    token = url.split("/b/")[1]
    assert _conteudo(_ferramenta(cliente, "/mcp", "identidade", {}, token=token))["bot"] == "bot:assistente-cp"
    # pausado: manifesto 403 e MCP 401
    bot_id = base.bots()[0]["id"]
    assert cliente.patch(f"/api/v1/bots/{bot_id}", json={"situacao": "pausado"}).status_code == 200
    assert cliente.get(_caminho(url)).status_code == 403
    assert _mcp(cliente, _caminho(url) + "/mcp", "initialize", {}).status_code == 403
    cliente.patch(f"/api/v1/bots/{bot_id}", json={"situacao": "ativo"})
    # trocar a URL derruba a anterior; revogar derruba tudo
    nova = cliente.post(f"/api/v1/bots/{bot_id}/url", json={}).json()["url"]
    assert cliente.get(_caminho(url)).status_code == 404 and cliente.get(_caminho(nova)).status_code == 200
    cliente.delete(f"/api/v1/bots/{bot_id}/url")
    assert cliente.get(_caminho(nova)).status_code == 404
    # dono desativado: o bot para
    nova = cliente.post(f"/api/v1/bots/{bot_id}/url", json={}).json()["url"]
    base.atualizar_usuario("ana@exemplo.com", ativo=False)
    assert cliente.get(_caminho(nova)).status_code == 404


def test_propostas_aprovacao_e_reversao(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente)
    bot = _criar_bot(cliente)
    url = _caminho(bot["url"])
    etag = cliente.get(url).headers["etag"]
    r = cliente.post(url + "/propostas", json={"titulo": "Regra de feriado", "descricao": "Incluir a regra de feriado.",
                                               "definicao": DEF | {"regras": DEF["regras"] + ["Feriado: dia útil seguinte."]}})
    assert r.status_code == 201 and r.json()["situacao"] == "pendente"
    pid = r.json()["id"]
    assert cliente.post(url + "/propostas", json={"titulo": "x", "descricao": "curta"}).status_code == 400
    # quem não é admin não decide; a edição no portal vira proposta
    assert cliente.post(f"/api/v1/propostas/{pid}/decidir", json={"aprovar": True}).status_code == 403
    r = cliente.post(f"/api/v1/bots/{bot['id']}/definicao", json={"definicao": DEF, "nota": "Ajuste meu"})
    assert r.status_code == 202 and r.json()["publicada"] is False
    assert len(cliente.get("/api/v1/propostas?situacao=pendente").json()) == 2
    _sair(cliente)
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    r = cliente.post(f"/api/v1/propostas/{pid}/decidir", json={"aprovar": True})
    assert r.status_code == 200 and r.json()["versao"] == 2
    assert cliente.post(f"/api/v1/propostas/{pid}/decidir", json={"aprovar": False}).status_code == 409
    m = cliente.get(url, headers={"If-None-Match": etag})
    assert m.status_code == 200 and "Feriado: dia útil seguinte." in m.json()["definicao"]["regras"]
    # reverter cria a versão 3 com o conteúdo da 1
    assert cliente.post(f"/api/v1/bots/{bot['id']}/reverter", json={"para": 1}).json()["versao"] == 3
    assert cliente.get(url).json()["definicao"]["regras"] == DEF["regras"]
    st = cliente.get(url + "/propostas").json()
    assert {p["situacao"] for p in st} == {"aprovada", "pendente"}
    assert cliente.post(url + "/estado", json={"situacao": "erro", "hash": "sha256:x", "mensagem": "falhou"}).status_code == 200
    assert base.bot(bot["id"])["ultima_situacao"] == "erro"


def test_bot_admin_aprova_sozinho(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    bot = _criar_bot(cliente, tipo="admin", nome="Bot chefe")
    url = _caminho(bot["url"])
    assert cliente.get(url).json()["papel_da_pessoa"] == "admin"
    r = cliente.post(url + "/propostas", json={"titulo": "Nova regra", "descricao": "Regra nova da diretoria.",
                                               "definicao": DEF | {"instrucoes": "Versão nova."}})
    assert r.status_code == 201 and r.json()["situacao"] == "aprovada" and r.json()["automatica"]
    assert cliente.get(url).json()["definicao"]["instrucoes"] == "Versão nova."
    # admin edita no portal: publica direto
    r = cliente.post(f"/api/v1/bots/{bot['id']}/definicao", json={"definicao": DEF})
    assert r.json()["publicada"] is True and r.json()["versao"] == 3


def test_validacao_e_log():
    with pytest.raises(ValueError):
        validar_definicao({"instrucoes": "x", "senha_do_banco": "1"})
    with pytest.raises(ValueError):
        validar_definicao({"modelo": {"api_key": "abc"}})
    d = validar_definicao({"instrucoes": " oi ", "skills": []})
    assert d["instrucoes"] == "oi" and d["autonomia"] == "sugerir"
    assert esconder_token('"GET /b/ftb_abcDEF123_-xyz/mcp HTTP/1.1"') == '"GET /b/ftb_***/mcp HTTP/1.1"'
    from foton.cli import EsconderTokenDoBot

    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s"', ("1.2.3.4", "GET", "/b/ftb_segredo123/pacote"), None)
    EsconderTokenDoBot().filter(rec)
    assert "segredo" not in rec.getMessage()


def test_oauth_so_com_bot_vinculado(ambiente):
    from test_oauth import REDIRECT, _login_oauth

    cliente, base, _ = ambiente
    base.salvar_oauth_cliente("foton-claude-code", "Claude Code", [REDIRECT])
    tok = _login_oauth(cliente, base, "ana@exemplo.com")["access_token"]
    assert _mcp(cliente, "/mcp", "initialize", {}, token=tok).status_code == 401  # sem bot vinculado
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    _entrar(cliente)
    bot = _criar_bot(cliente)
    assert cliente.patch(f"/api/v1/bots/{bot['id']}", json={"oauth_client_id": "foton-claude-code"}).status_code == 403
    _sair(cliente)
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    assert cliente.patch(f"/api/v1/bots/{bot['id']}", json={"oauth_client_id": "foton-claude-code"}).status_code == 200
    eu = _conteudo(_ferramenta(cliente, "/mcp", "identidade", {}, token=tok))
    assert eu["bot"] == "bot:assistente-cp" and eu["dono"] == "ana@exemplo.com"
    lista = {d["titulo"] for d in _conteudo(_ferramenta(cliente, "/mcp", "listar_documentos", {}, token=tok))}
    assert lista == {"Contas a pagar diário"}


# ------------------------------------------------------------- credenciais (v0.6)
CRED = {"nome": "Omie - chave do app", "descricao": "Lê contas a pagar", "onde_obter": "Omie > Configurações > API",
        "escopo_minimo": "somente leitura", "obrigatoria": True}


def test_detector_de_segredos():
    from foton.segredos import detectar_segredo

    for ruim in ["senha: Omie2024!x", "password = abc12345XYZ", "use sk-abcdefghijklmnopqrstuv1234", "xai-ABCDEFGHIJKLMNOPQRSTUVW",
                 "ghp_abcdefghijklmnopqrstuvwxyz1234", "Authorization: Bearer abcdefghijklmnopqrstuvwxyz",
                 "eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.SflKxwRJSMeKKF2QT4", "postgres://user:s3nha@host/db",
                 "-----BEGIN RSA PRIVATE KEY-----", "o token é a1b2c3d4e5f6", "AKIAABCDEFGHIJKLMNOP"]:
        assert detectar_segredo(ruim), ruim
    for ok in ["Senha do Omie", "Peça a senha à pessoa e guarde no cofre", "Onde obter: Omie > Configurações > API",
               "token de acesso do GrokBot (escopo leitura)", "A senha deve ter 12 caracteres", None, ""]:
        assert detectar_segredo(ok) is None, ok


def test_credenciais_na_definicao():
    d = validar_definicao({"instrucoes": "x", "credenciais": [CRED, {"nome": "Chave do banco"}]})
    assert d["credenciais"][0] == CRED | {"servico": "", "tipo": "login", "quantidade": 1}
    assert d["credenciais"][1]["obrigatoria"] is True and d["credenciais"][1]["onde_obter"] == ""
    # credencial por serviço, tipo e quantidade (sem nome de item no cofre do cliente)
    v = validar_definicao({"credenciais": [{"nome": "Contas de e-mail", "servico": "Gmail / Outlook", "tipo": "login",
                                            "quantidade": "variavel"}]})["credenciais"][0]
    assert v["quantidade"] == "variavel" and v["servico"] == "Gmail / Outlook"
    assert validar_definicao({"instrucoes": "x"})["credenciais"] == []
    for invalida in [[CRED | {"valor": "abc"}], [CRED, CRED], [{"descricao": "sem nome"}], "texto",
                     [CRED | {"descricao": "senha: Omie2024!x"}], [CRED | {"obrigatoria": "sim"}],
                     [CRED | {"tipo": "cartao"}], [CRED | {"quantidade": 0}], [CRED | {"quantidade": "muitas"}]]:
        with pytest.raises(ValueError):
            validar_definicao({"instrucoes": "x", "credenciais": invalida})


def test_credenciais_no_manifesto_pacote_e_mcp(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente)
    bot = _criar_bot(cliente, definicao=DEF | {"observacoes": "Responda objetivo.",
                                                "credenciais": [CRED, {"nome": "Bradesco token", "obrigatoria": False}]})
    caminho = _caminho(bot["url"])
    m = cliente.get(caminho).json()
    assert [c["nome"] for c in m["credenciais_necessarias"]] == ["Omie - chave do app", "Bradesco token"]
    assert "só nesta máquina" in m["regra_credenciais"] and "Nunca repita o valor" in m["regra_credenciais"]
    agents = next(a for a in cliente.get(caminho + "/pacote").json()["arquivos"] if a["caminho"] == "AGENTS.md")["conteudo"]
    assert "## Observações para o bot" in agents and "Responda objetivo." in agents
    assert agents.index("Regra de ouro") < agents.index("## Observações para o bot")
    assert "## Credenciais necessárias" in agents and "Omie - chave do app" in agents and "opcional" in agents
    eu = _conteudo(_ferramenta(cliente, caminho + "/mcp", "meu_bot", {}))
    assert eu["credenciais_necessarias"][0]["escopo_minimo"] == "somente leitura" and eu["regra_credenciais"]
    # bot sem credenciais (versão antiga) continua válido
    sem = _criar_bot(cliente, nome="Sem creds", definicao=DEF)
    assert cliente.get(_caminho(sem["url"])).json()["credenciais_necessarias"] == []


def test_fóton_recusa_segredos_em_tudo(ambiente, tmp_path):
    cliente, base, _ = ambiente
    _entrar(cliente)
    url = _criar_bot(cliente)["url"]
    mcp = _caminho(url) + "/mcp"
    # aprendizado
    r = _ferramenta(cliente, mcp, "gravar_aprendizado", {"titulo": "Acesso", "setor": "financeiro", "atribuicao": "contas-a-pagar",
                                                         "conteudo": "Para entrar no Omie use a senha: Omie2024!x sempre."})
    r = _conteudo(r)
    assert r["ok"] is False and "segredo" in r["erro"] and r["o_que_fazer"]
    # proposta
    r = _ferramenta(cliente, mcp, "propor_melhoria_bot", {"titulo": "Chave", "descricao": "Guardar sk-abcdefghijklmnopqrstuv1234 no bot"})
    assert _conteudo(r)["ok"] is False
    # definição pelo portal
    r = cliente.post(f"/api/v1/bots/{_criar_bot(cliente, nome='Outro')['id']}/definicao",
                     json={"definicao": DEF | {"instrucoes": "token = a1b2c3d4e5f6g7"}})
    assert r.status_code == 400
    # ingestão de documento
    from foton.ingestao import ingerir_pasta

    pasta = tmp_path / "conhecimento" / "administrativo" / "financeiro"
    pasta.mkdir(parents=True)
    (pasta / "bom.md").write_text("# Bom\n\nRotina sem segredo nenhum, só passos.", encoding="utf-8")
    (pasta / "ruim.md").write_text("# Ruim\n\nlogin do Omie, senha: Omie2024!x", encoding="utf-8")
    rel = ingerir_pasta(base, tmp_path / "conhecimento")
    assert "administrativo/financeiro/ruim.md" in rel.erros and "segredo" in rel.erros["administrativo/financeiro/ruim.md"]
    assert "administrativo/financeiro/bom.md" in rel.novos_ou_alterados


# ------------------------------------------------------------- v0.7: conexão, permissões e cadastro por bot
def test_manifesto_explica_conexao_e_permissoes(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente)
    url = _criar_bot(cliente, definicao=DEF | {"credenciais": [{"nome": "Contas de e-mail", "servico": "Gmail",
                                                                "quantidade": "variavel"}]})["url"]
    m = cliente.get(_caminho(url)).json()
    assert next(iter(m)) == "leia_primeiro" and "configuração oficial" in m["leia_primeiro"]
    assert "Gerar URL nova" in m["leia_primeiro"]
    assert m["como_conectar"]["mcp"]["url"] == url + "/mcp" and "sem_mcp" in m["como_conectar"]
    assert {"se_algo_der_errado", "como_criar_bots"} <= set(m) and len(m["se_algo_der_errado"]) >= 8
    assert "caminho_1_url_do_bot" in m["como_conectar"] and "credenciais da pessoa" in m["como_conectar"]["caminho_2_login_da_pessoa"]["aviso"]
    assert any("pasta de trabalho" in p for p in m["permissoes_recomendadas"])
    assert any("credenciais" in p for p in m["permissoes_recomendadas"])  # bot com credenciais
    assert "nunca por um nome" in m["regra_credenciais"] and "variavel" in m["regra_credenciais"]
    agents = next(a for a in cliente.get(_caminho(url) + "/pacote").json()["arquivos"] if a["caminho"] == "AGENTS.md")["conteudo"]
    assert "Permissões mínimas recomendadas" in agents and "quantidade variável" in agents
    assert "## Se algo der errado" in agents and "## Quando pedirem para criar um bot" in agents


def test_submeter_bot_pendente_e_aprovacao_automatica(ambiente):
    cliente, base, _ = ambiente
    NOVO = {"nome": "Leitor Financeiro", "descricao": "Lê e-mails do financeiro", "instrucoes": "Resuma os e-mails.",
            "consumo": [{"cofre": "administrativo", "setor": "financeiro"}],
            "credenciais": [{"nome": "Contas de e-mail", "servico": "Gmail", "tipo": "login", "quantidade": "variavel"}]}
    # bot de um membro: fica aguardando, sem URL
    _entrar(cliente)
    comum = _criar_bot(cliente, nome="Bot comum", consumo=[{"cofre": "administrativo", "setor": "financeiro"}], gravacao=None)
    r = _conteudo(_ferramenta(cliente, _caminho(comum["url"]) + "/mcp", "submeter_bot", NOVO))
    assert r["ok"] and r["situacao"] == "aguardando" and "url" not in r and "aprovação" in r["proximo_passo"]
    novo = base.bot(r["id"])
    assert novo["situacao"] == "aguardando" and novo["dono"] == "ana@exemplo.com" and not novo["url_ativa"]
    assert novo["consumo"] == [{"cofre": "administrativo", "setor": "financeiro"}]
    # tipo admin por quem não é admin: recusa didática
    r = _conteudo(_ferramenta(cliente, _caminho(comum["url"]) + "/mcp", "submeter_bot", NOVO | {"nome": "Outro", "tipo": "admin"}))
    assert r["ok"] is False and r["o_que_fazer"] and r["exemplo_correto"]
    # nó que a pessoa não lê
    r = _conteudo(_ferramenta(cliente, _caminho(comum["url"]) + "/mcp", "submeter_bot",
                              NOVO | {"nome": "Terceiro", "consumo": [{"cofre": "comercial"}]}))
    assert r["ok"] is False and "exemplo_correto" in r
    _sair(cliente)
    # admin aprova e gera a URL; não aprova sem consumo
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    assert cliente.post(f"/api/v1/bots/{novo['id']}/aprovar").status_code == 200
    # bot admin + pessoa admin: aprovado na hora, com URL
    adm = _criar_bot(cliente, nome="Bot Admin", tipo="admin")
    mcp = _caminho(adm["url"]) + "/mcp"
    r = _conteudo(_ferramenta(cliente, mcp, "submeter_bot", NOVO | {"nome": "Leitor Dois", "tipo": "admin"}))
    assert r["ok"] and r["situacao"] == "ativo" and r["url"].startswith("https://foton.teste/b/ftb_")
    assert cliente.get(_caminho(r["url"])).status_code == 200
    assert base.bot(r["id"])["tipo"] == "admin"
    # segredo: recusa com orientação, nada é criado
    antes = len(base.bots())
    r = _conteudo(_ferramenta(cliente, mcp, "submeter_bot", NOVO | {"nome": "Com segredo", "instrucoes": "senha: Omie2024!x"}))
    assert r["ok"] is False and "segredo" in r["erro"] and r["o_que_fazer"] and r["exemplo_correto"]
    assert len(base.bots()) == antes
    r = _conteudo(_ferramenta(cliente, mcp, "submeter_bot", NOVO | {"nome": "Qtd ruim", "credenciais": [
        {"nome": "x", "quantidade": "muitas"}]}))
    assert r["ok"] is False and "quantidade" in r["erro"]
    assert any(a["acao"] == "bot.submissao" for a in base.auditoria())
    # aprovar o que não está aguardando, recusar, e PATCH
    assert cliente.post(f"/api/v1/bots/{novo['id']}/aprovar").status_code == 409


def test_aprovacao_exige_consumo_e_recusa(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    bot_id, token = base.criar_bot(chave="p", nome="Pendente", descricao="", dono="adm@exemplo.com", tipo="normal", cliente="openbot",
                                   consumo=[], gravacao=None, definicao=validar_definicao({"instrucoes": "x"}), aguardando=True)
    assert token is None
    assert cliente.post(f"/api/v1/bots/{bot_id}/aprovar").status_code == 409  # sem consumo
    assert cliente.post(f"/api/v1/bots/{bot_id}/url").status_code == 409
    assert cliente.patch(f"/api/v1/bots/{bot_id}", json={"situacao": "ativo"}).status_code == 409
    assert cliente.post(f"/api/v1/bots/{bot_id}/recusar").status_code == 200
    assert base.bot(bot_id)["situacao"] == "arquivado"
    assert cliente.post(f"/api/v1/bots/{bot_id}/recusar").status_code == 409


def test_skill_padrao_criar_bot(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente)
    bot = _criar_bot(cliente)
    caminho = _caminho(bot["url"])
    m = cliente.get(caminho).json()
    sk = next(s for s in m["skills_padrao"] if s["nome"] == "criar-bot")
    assert "uma pergunta por vez" in sk["conteudo"].lower() and "submeter_bot" in sk["conteudo"]
    arquivos = {a["caminho"]: a["conteudo"] for a in cliente.get(caminho + "/pacote").json()["arquivos"]}
    assert "skills/criar-bot/SKILL.md" in arquivos and "`criar-bot`" in arquivos["AGENTS.md"]
    eu = _conteudo(_ferramenta(cliente, caminho + "/mcp", "meu_bot", {}))
    assert eu["skills_padrao"][0]["nome"] == "criar-bot"
    # a pessoa comum vê, mas não ajusta
    assert cliente.get("/api/v1/skills-padrao").json()[0]["editada"] is False
    assert cliente.put("/api/v1/skills-padrao/criar-bot", json={"conteudo": "novo"}).status_code == 403
    # nome reservado em skill do bot
    with pytest.raises(ValueError):
        validar_definicao({"skills": [{"nome": "Criar bot", "descricao": "x", "conteudo": "y"}]})
    # admin ajusta: o manifesto muda (hash novo); segredo é recusado; restaurar volta ao padrão
    _sair(cliente)
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    assert cliente.put("/api/v1/skills-padrao/criar-bot", json={"conteudo": "senha: Omie2024!x"}).status_code == 400
    assert cliente.put("/api/v1/skills-padrao/criar-bot", json={"conteudo": "# Criar bot\n\nPergunte o nome primeiro."}).status_code == 200
    m2 = cliente.get(caminho).json()
    assert m2["skills_padrao"][0]["conteudo"].startswith("# Criar bot\n\nPergunte") and m2["hash"] != m["hash"]
    assert cliente.get("/api/v1/skills-padrao").json()[0]["editada"] is True
    assert cliente.delete("/api/v1/skills-padrao/criar-bot").status_code == 200
    assert cliente.get(caminho).json()["hash"] == m["hash"]


# ------------------------------------------------------------- v0.8: gravação, propor_documento e auto-aprovação restrita
DOC = {"titulo": "Monitoramento de e-mails do financeiro", "setor": "financeiro",
       "conteudo": "# Objetivo\n\nLer as caixas indicadas e resumir cobranças, boletos e notas fiscais.\n\n## Passo a passo\n1. Abrir a caixa.\n2. Resumir."}


def test_recusa_de_gravacao_explica_o_que_fazer(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    mcp = _caminho(_criar_bot(cliente, nome="Sem lugar", gravacao=None)["url"]) + "/mcp"
    for ferramenta in ("gravar_aprendizado", "propor_documento"):
        r = _conteudo(_ferramenta(cliente, mcp, ferramenta, DOC))
        assert r["ok"] is False and "Onde grava aprendizados" in r["o_que_fazer"] and "Editar cadastro" in r["o_que_fazer"]
        assert r["exemplo_correto"]


def test_propor_documento_no_setor_inteiro(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    # a tela oferece o setor inteiro para quem pode gravar nele
    nos = cliente.get("/api/v1/nos").json()
    setor = next(s for c in nos if c["cofre"] == "administrativo" for s in c["setores"] if s["setor"] == "financeiro")
    assert setor["grava"] is True
    bot = _criar_bot(cliente, nome="Aurora", consumo=[{"cofre": "administrativo", "setor": "financeiro"}],
                     gravacao={"cofre": "administrativo", "setor": "financeiro"})
    mcp = _caminho(bot["url"]) + "/mcp"
    r = _conteudo(_ferramenta(cliente, mcp, "propor_documento", DOC))  # direto na raiz do setor
    assert r["status"] == "pendente" and r["setor"] == "financeiro" and not r["atribuicao"]
    doc = base.obter(r["documento_id"])[0]
    assert doc.origem == "rotina" and doc.status == "pendente" and "/rotinas/" in doc.caminho
    r2 = _conteudo(_ferramenta(cliente, mcp, "propor_documento", DOC | {"titulo": "Outra rotina", "atribuicao": "contas-a-pagar"}))
    assert r2["atribuicao"] == "contas-a-pagar"
    # outro setor: recusa didática com o lugar permitido
    fora = _conteudo(_ferramenta(cliente, mcp, "propor_documento", DOC | {"setor": "fiscal"}))
    assert fora["ok"] is False and "financeiro" in fora["erro"]
    # conteúdo com segredo e conteúdo curto: recusa com exemplo
    assert _conteudo(_ferramenta(cliente, mcp, "propor_documento", DOC | {"conteudo": "senha: Omie2024!x " * 5}))["ok"] is False
    assert _conteudo(_ferramenta(cliente, mcp, "propor_documento", DOC | {"conteudo": "curto"}))["ok"] is False
    # membro só com uma atribuição não pode escolher o setor inteiro
    _sair(cliente)
    _entrar(cliente)
    nos = cliente.get("/api/v1/nos").json()
    setor = next(s for c in nos if c["cofre"] == "administrativo" for s in c["setores"] if s["setor"] == "financeiro")
    assert setor["grava"] is False
    r = cliente.post("/api/v1/bots", json={"nome": "Ana bot", "cliente": "openbot", "definicao": DEF,
                                           "consumo": [{"cofre": "administrativo", "setor": "financeiro"}],
                                           "gravacao": {"cofre": "administrativo", "setor": "financeiro"}})
    assert r.status_code == 400


def test_bot_admin_so_aprova_sozinho_instrucoes(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    bot = _criar_bot(cliente, tipo="admin", nome="Bot chefe")
    url = _caminho(bot["url"])
    ok = cliente.post(url + "/propostas", json={"titulo": "Regra", "descricao": "x" * 30,
                                                "definicao": DEF | {"regras": ["Nova regra."]}}).json()
    assert ok["automatica"] is True and "propor_documento" in ok["aviso"]
    # skill nova e credencial nova esperam uma pessoa
    nova = DEF | {"skills": DEF["skills"] + [{"nome": "Cobrança", "descricao": "x", "conteudo": "Passo 1"}]}
    r = cliente.post(url + "/propostas", json={"titulo": "Skill", "descricao": "x" * 30, "definicao": nova}).json()
    assert r["automatica"] is False and r["situacao"] == "pendente" and "skills" in r["aviso"]
    r = cliente.post(url + "/propostas", json={"titulo": "Cred", "descricao": "x" * 30,
                                               "definicao": DEF | {"credenciais": [{"nome": "Omie"}]}}).json()
    assert r["automatica"] is False
    assert cliente.get(url).json()["definicao"]["skills"] == DEF["skills"]


# ------------------------------------------------------------- v0.8.1: recusas explicadas e escopos do app vinculado
def test_url_do_bot_pausado_nao_aciona_oauth(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente)
    bot = _criar_bot(cliente)
    mcp = _caminho(bot["url"]) + "/mcp"
    assert _mcp(cliente, mcp, "initialize", {}).status_code == 200
    assert cliente.patch(f"/api/v1/bots/{bot['id']}", json={"situacao": "pausado"}).status_code == 200
    r = _mcp(cliente, mcp, "initialize", {})
    assert r.status_code == 403 and "pausado" in r.json()["erro"] and "www-authenticate" not in r.headers
    assert any(a["acao"] == "mcp.recusado" and "pausado" in json.dumps(a["detalhes"]) for a in base.auditoria())


def test_oauth_recusado_registra_o_motivo_e_vinculo_da_escopo_de_propor(ambiente):
    from test_oauth import REDIRECT, _login_oauth

    from foton.cli import diagnostico_oauth

    cliente, base, _ = ambiente
    base.salvar_oauth_cliente("foton-claude-code", "Claude Code", [REDIRECT])
    tok = _login_oauth(cliente, base, "ana@exemplo.com")["access_token"]
    assert _mcp(cliente, "/mcp", "initialize", {}, token=tok).status_code == 401  # sem bot vinculado
    rec = [a for a in base.auditoria() if a["acao"] == "mcp.recusado"]
    assert rec and "sem bot ATIVO vinculado" in rec[0]["detalhes"]["motivo"] and rec[0]["alvo"] == "foton-claude-code"
    assert tok not in json.dumps(base.auditoria())  # o token nunca vai para a auditoria
    # vinculado a um bot pausado: o motivo diz qual bot e qual situação
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    bot = _criar_bot(cliente, gravacao=None)
    cliente.patch(f"/api/v1/bots/{bot['id']}", json={"oauth_client_id": "foton-claude-code", "situacao": "pausado"})
    from foton.config import Config  # noqa: F401

    assert _mcp(cliente, "/mcp", "initialize", {}, token=tok).status_code == 401
    assert any("assistente-cp (pausado)" in json.dumps(a["detalhes"]) for a in base.auditoria() if a["acao"] == "mcp.recusado")
    # ativo: entra e o app vinculado tem leitura e proposta, mesmo que o login tenha pedido só leitura
    cliente.patch(f"/api/v1/bots/{bot['id']}", json={"situacao": "ativo"})
    eu = _conteudo(_ferramenta(cliente, "/mcp", "identidade", {}, token=tok))
    assert "conhecimento:propor" in eu["escopos"]


def test_diagnostico_dos_apps_oauth(tmp_path):
    from foton.cli import diagnostico_oauth
    from test_oauth import REDIRECT

    base = Base(tmp_path / "d.db", HashEmbedder())
    base.salvar_usuario("adm@exemplo.com", "Adm", hash_senha("senha-admin-123"), papel="admin")
    base.salvar_oauth_cliente("e0d7c32a-aaaa", "OpenBot", [REDIRECT])
    linhas = diagnostico_oauth(tmp_path / "d.db")
    assert any("SEM BOT VINCULADO" in l for l in linhas) and any(l.startswith("ATENÇÃO") for l in linhas)
    bot_id, _ = base.criar_bot(chave="a", nome="Aurora", descricao="", dono="adm@exemplo.com", tipo="admin", cliente="openbot",
                               consumo=[{"cofre": "administrativo"}], gravacao=None, definicao=validar_definicao({"instrucoes": "x"}))
    base.atualizar_bot(bot_id, oauth_client_id="e0d7c32a-aaaa")
    linhas = diagnostico_oauth(tmp_path / "d.db")
    assert any("bot a (ativo)" in l for l in linhas) and not any(l.startswith("ATENÇÃO") for l in linhas)
    assert diagnostico_oauth(tmp_path / "nao-existe.db") == []


# ------------------------------------------------------------- v0.8.2: revisão de propostas no portal (só admin)
def test_revisao_de_rotinas_e_aprendizados_so_admin(ambiente):
    cliente, base, docs = ambiente
    _entrar(cliente, "adm@exemplo.com", "senha-admin-123")
    bot = _criar_bot(cliente, nome="Aurora", consumo=[{"cofre": "administrativo", "setor": "financeiro"}],
                     gravacao={"cofre": "administrativo", "setor": "financeiro"})
    mcp = _caminho(bot["url"]) + "/mcp"
    rot = _conteudo(_ferramenta(cliente, mcp, "propor_documento", DOC))["documento_id"]
    apr = _conteudo(_ferramenta(cliente, mcp, "gravar_aprendizado", {
        "titulo": "Feriado", "conteudo": "No feriado, pagar no próximo dia útil sem multa.", "setor": "financeiro"}))["documento_id"]
    lista = cliente.get("/api/v1/revisao").json()
    por_id = {d["id"]: d for d in lista}
    assert set(por_id) == {rot, apr} and por_id[rot]["origem"] == "rotina" and por_id[rot]["autor"]
    assert "Objetivo" in cliente.get(f"/api/v1/documentos/{rot}").json()["conteudo"]
    # aprovar e rejeitar, com auditoria; o que já foi decidido não decide de novo
    assert cliente.post(f"/api/v1/revisao/{rot}/decidir", json={"aprovar": True, "motivo": "ok"}).status_code == 200
    assert cliente.post(f"/api/v1/revisao/{apr}/decidir", json={"aprovar": False}).status_code == 200
    assert cliente.post(f"/api/v1/revisao/{rot}/decidir", json={"aprovar": True}).status_code == 409
    assert cliente.post(f"/api/v1/revisao/{rot}/decidir", json={"aprovar": "sim"}).status_code == 400
    assert base.obter(rot)[0].status == "aprovado" and base.obter(apr)[0].status == "rejeitado"
    assert cliente.get("/api/v1/revisao").json() == []
    acoes = {a["acao"]: a for a in base.auditoria()}
    assert acoes["documento.aprovar"]["ator"] == "adm@exemplo.com" and acoes["documento.aprovar"]["detalhes"]["motivo"] == "ok"
    assert "documento.rejeitar" in acoes
    # documento comum aprovado não entra na fila
    assert cliente.post("/api/v1/revisao/%d/decidir" % list(docs.values())[0], json={"aprovar": False}).status_code == 409
    # membro não vê nem decide
    _sair(cliente)
    _entrar(cliente)
    assert cliente.get("/api/v1/revisao").status_code == 403
    assert cliente.post(f"/api/v1/revisao/{rot}/decidir", json={"aprovar": False}).status_code == 403
    assert base.obter(rot)[0].status == "aprovado"
