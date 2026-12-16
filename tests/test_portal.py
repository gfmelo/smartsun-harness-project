from pathlib import Path

import pytest
from starlette.testclient import TestClient

from foton.base import Base
from foton.config import Config, ler_tokens
from foton.embeddings import HashEmbedder
from foton.portal import Tentativas, conferir_senha, hash_senha
from foton.servidor import criar_app_http
from foton.trechos import dividir

ESTRUTURA = """
cofres:
  administrativo:
    nome: Administrativo
    setores:
      financeiro:
        nome: Financeiro
        atribuicoes:
          contas-a-pagar: Contas a pagar
          conciliacao-bancaria: Conciliação bancária
      fiscal:
        nome: Fiscal
        atribuicoes: [Entrada de notas]
"""


@pytest.fixture
def ambiente(tmp_path: Path):
    base = Base(tmp_path / "p.db", HashEmbedder())
    texto = "# Contas a pagar diário\n\n## Passo a passo\nConferir boletos programados e pagar os autorizados."
    for cofre, setor, atr, titulo in [
        ("administrativo", "Financeiro", "Contas a pagar", "Contas a pagar diário"),
        ("comercial", "vendas", "propostas", "Proposta padrão"),
    ]:
        base.salvar_documento(caminho=f"{cofre}/{titulo}.md", titulo=titulo, conteudo=texto,
                              trechos=dividir(texto, 1200, 200), cofre=cofre, setor=setor, atribuicao=atr)
    base.salvar_usuario("adm@exemplo.com", "Adm", hash_senha("senha-admin-123"), papel="admin")
    base.salvar_usuario("ana@exemplo.com", "Ana", hash_senha("senha-forte-123"), ["administrativo"])
    (tmp_path / "estrutura.yaml").write_text(ESTRUTURA, encoding="utf-8")
    config = Config(modelo_embeddings="hash", tokens=ler_tokens("grok:tok-agente:administrativo"),
                    estrutura=tmp_path / "estrutura.yaml")
    with TestClient(criar_app_http(config, base), base_url="https://foton.teste") as cliente:
        yield cliente, base


def _entrar(cliente, senha="senha-forte-123"):
    return cliente.post("/api/v1/sessao", json={"email": "ANA@exemplo.com", "senha": senha})


def _entrar_admin(cliente):
    return cliente.post("/api/v1/sessao", json={"email": "adm@exemplo.com", "senha": "senha-admin-123"})


def test_senha_scrypt():
    h = hash_senha("abc-123-xyz")
    assert h.startswith("scrypt$") and "abc-123-xyz" not in h
    assert conferir_senha("abc-123-xyz", h) and not conferir_senha("outra", h)
    assert not conferir_senha("x", "lixo")


def test_pagina_e_cabecalhos(ambiente):
    cliente, _ = ambiente
    r = cliente.get("/")
    assert r.status_code == 200 and "Fóton" in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert cliente.get("/portal/app.js").status_code == 200
    assert cliente.get("/saude").json()["ok"] is True


def test_api_exige_login(ambiente):
    cliente, _ = ambiente
    for rota in ("/api/v1/eu", "/api/v1/mapa?cofre=administrativo", "/api/v1/documentos/1", "/api/v1/busca?q=x"):
        assert cliente.get(rota).status_code == 401
    # o token de agente não abre o portal, e o cookie não abre o MCP
    assert cliente.get("/api/v1/eu", headers={"Authorization": "Bearer tok-agente"}).status_code == 401
    _entrar(cliente)
    assert cliente.post("/mcp", json={}).status_code == 401


def test_login_sessao_e_logout(ambiente):
    cliente, base = ambiente
    assert _entrar(cliente, "errada").status_code == 401
    r = _entrar(cliente)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie
    valor = cliente.cookies.get("foton_sessao")
    assert valor and not base._ler("SELECT 1 FROM sessoes WHERE id=?", (valor,))  # só o hash é guardado
    eu = cliente.get("/api/v1/eu").json()
    assert eu["nome"] == "Ana" and eu["mcp_url"] == "https://foton.teste/mcp"
    cofres = {c["cofre"]: c for c in eu["cofres"]}
    assert set(cofres) == {"administrativo"}  # comercial existe, mas Ana não tem acesso
    assert cofres["administrativo"]["setores"] == 2
    cliente.delete("/api/v1/sessao")
    cliente.cookies.set("foton_sessao", valor)  # reaproveitar o cookie antigo não funciona
    assert cliente.get("/api/v1/eu").status_code == 401


def test_login_so_aceita_json(ambiente):
    cliente, _ = ambiente
    r = cliente.post("/api/v1/sessao", data={"email": "ana@exemplo.com", "senha": "senha-forte-123"})
    assert r.status_code == 415


def test_mapa_mescla_estrutura_declarada(ambiente):
    cliente, _ = ambiente
    _entrar(cliente)
    m = cliente.get("/api/v1/mapa?cofre=administrativo").json()
    setores = {s["setor"]: s for s in m["setores"]}
    assert set(setores) == {"financeiro", "fiscal"}
    atrs = {a["atribuicao"]: a for a in setores["financeiro"]["atribuicoes"]}
    assert atrs["conciliacao-bancaria"]["nome"] == "Conciliação bancária" and atrs["conciliacao-bancaria"]["documentos"] == []
    assert atrs["contas-a-pagar"]["documentos"][0]["titulo"] == "Contas a pagar diário"
    assert [a["nome"] for a in setores["fiscal"]["atribuicoes"]] == ["Entrada de notas"]
    assert cliente.get("/api/v1/mapa?cofre=comercial").status_code == 404


def test_documento_busca_e_skill(ambiente):
    cliente, base = ambiente
    _entrar(cliente)
    doc_adm = base.listar(cofres=["administrativo"])[0].id
    doc_com = base.listar(cofres=["comercial"])[0].id
    d = cliente.get(f"/api/v1/documentos/{doc_adm}").json()
    assert d["setor_nome"] == "Financeiro" and "boletos" in d["conteudo"]
    assert cliente.get(f"/api/v1/documentos/{doc_com}").status_code == 404
    res = cliente.get("/api/v1/busca?q=boletos programados&cofre=administrativo").json()
    assert res and res[0]["titulo"] == "Contas a pagar diário"
    assert all(r["titulo"] != "Proposta padrão" for r in cliente.get("/api/v1/busca?q=boletos programados").json())
    assert cliente.get("/api/v1/busca?q=x&cofre=comercial").status_code == 404
    s = cliente.get("/api/v1/skill?cofre=administrativo")
    assert s.status_code == 200 and "name: foton-administrativo" in s.text and "https://foton.teste/mcp" in s.text
    assert "Financeiro, Fiscal" in s.text


def test_desativar_usuario_encerra_sessao(ambiente):
    cliente, base = ambiente
    _entrar(cliente)
    base.desativar_usuario("ana@exemplo.com")
    assert cliente.get("/api/v1/eu").status_code == 401
    assert _entrar(cliente).status_code == 401


def test_bloqueio_por_tentativas():
    t = Tentativas(limite=3, janela=60)
    for _ in range(3):
        assert not t.bloqueado("e:a")
        t.falhou("e:a")
    assert t.bloqueado("e:a") and not t.bloqueado("e:b")


# ---------------------------------------------------------------- tokens e administração
def _novo_usuario(cliente, email, papel="membro", acesso=None):
    return cliente.post("/api/v1/admin/usuarios", json={
        "email": email, "nome": email.split("@")[0], "senha": "outra-senha-123", "papel": papel,
        "acesso": acesso if acesso is not None else [{"cofre": "administrativo", "setor": "financeiro"}]})


def test_admin_gerencia_usuarios(ambiente):
    cliente, base = ambiente
    _entrar_admin(cliente)
    eu = cliente.get("/api/v1/eu").json()
    assert eu["papel"] == "admin" and eu["acesso"] is None
    r = _novo_usuario(cliente, "bia@exemplo.com")
    assert r.status_code == 201 and r.json()["papel"] == "membro"
    assert r.json()["acesso"] == [{"cofre": "administrativo", "setor": "financeiro"}]
    assert _novo_usuario(cliente, "bia@exemplo.com").status_code == 409
    assert cliente.post("/api/v1/admin/usuarios", json={"email": "x@y.com", "nome": "X", "senha": "curta"}).status_code == 400
    assert cliente.post("/api/v1/admin/usuarios", json={
        "email": "x@y.com", "nome": "X", "senha": "senha-longa-1", "acesso": [{"setor": "fiscal"}]}).status_code == 400
    r = cliente.patch("/api/v1/admin/usuarios/bia@exemplo.com", json={
        "acesso": [{"cofre": "administrativo", "setor": "fiscal", "atribuicao": "entrada-de-notas"}], "senha": "nova-senha-456"})
    assert r.status_code == 200 and r.json()["acesso"][0]["atribuicao"] == "entrada-de-notas"
    lista = {u["email"]: u for u in cliente.get("/api/v1/admin/usuarios").json()}
    assert set(lista) == {"adm@exemplo.com", "ana@exemplo.com", "bia@exemplo.com"}
    assert "senha" not in lista["bia@exemplo.com"]
    acoes = [(a["acao"], a.get("detalhes")) for a in cliente.get("/api/v1/admin/auditoria").json()]
    assert any(a == "usuario.criar" for a, _ in acoes) and any(a == "usuario.editar" for a, _ in acoes)
    assert "nova-senha-456" not in str(acoes)
    cliente.delete("/api/v1/sessao")
    assert cliente.post("/api/v1/sessao", json={"email": "bia@exemplo.com", "senha": "nova-senha-456"}).status_code == 200


def test_membro_nao_acessa_admin(ambiente):
    cliente, _ = ambiente
    _entrar(cliente)
    assert cliente.get("/api/v1/eu").json()["papel"] == "membro"
    for rota in ("/api/v1/admin/usuarios", "/api/v1/admin/conexoes", "/api/v1/admin/clientes", "/api/v1/admin/auditoria", "/api/v1/admin/estrutura"):
        assert cliente.get(rota).status_code == 403
    assert _novo_usuario(cliente, "c@exemplo.com").status_code == 403


def test_nao_remove_ultimo_admin(ambiente):
    cliente, _ = ambiente
    _entrar_admin(cliente)
    assert cliente.patch("/api/v1/admin/usuarios/adm@exemplo.com", json={"papel": "membro"}).status_code == 409
    assert cliente.patch("/api/v1/admin/usuarios/adm@exemplo.com", json={"ativo": False}).status_code == 409
    assert cliente.patch("/api/v1/admin/usuarios/ana@exemplo.com", json={"papel": "admin"}).status_code == 200
    assert cliente.patch("/api/v1/admin/usuarios/adm@exemplo.com", json={"papel": "membro"}).status_code == 200


REDIRECT = "http://localhost:3999/retorno"


def _pkce():
    import base64, hashlib, secrets
    verificador = secrets.token_urlsafe(48)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    return verificador, desafio


def _pedir_autorizacao(cliente, desafio, client_id="claude-teste"):
    """Faz o /authorize do MCP e devolve o id do pedido mostrado na página de consentimento."""
    from urllib.parse import parse_qs, urlparse
    r = cliente.get("/authorize", params={
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT,
        "code_challenge": desafio, "code_challenge_method": "S256", "state": "xyz",
        "scope": "conhecimento:ler conhecimento:propor"}, follow_redirects=False)
    assert r.status_code in (302, 303, 307), r.text
    destino = urlparse(r.headers["location"])
    assert destino.path == "/portal/autorizar"
    return parse_qs(destino.query)["pedido"][0]


def test_admin_cadastra_cliente_oauth(ambiente):
    cliente, _ = ambiente
    _entrar_admin(cliente)
    ruim = {"client_id": "Com Espaco", "nome": "X", "redirect_uris": [REDIRECT]}
    assert cliente.post("/api/v1/admin/clientes", json=ruim).status_code == 400
    http = {"client_id": "app-x", "nome": "X", "redirect_uris": ["http://exemplo.com/cb"]}
    assert cliente.post("/api/v1/admin/clientes", json=http).status_code == 400
    ok = {"client_id": "claude-teste", "nome": "Claude de teste", "redirect_uris": [REDIRECT]}
    assert cliente.post("/api/v1/admin/clientes", json=ok).status_code == 201
    lista = cliente.get("/api/v1/admin/clientes").json()
    assert [c["client_id"] for c in lista] == ["claude-teste"] and lista[0]["ativo"]
    assert cliente.post("/api/v1/admin/clientes/claude-teste/desativar", json={}).status_code == 200
    assert not cliente.get("/api/v1/admin/clientes").json()[0]["ativo"]
    acoes = [a["acao"] for a in cliente.get("/api/v1/admin/auditoria").json()]
    assert "cliente.salvar" in acoes and "cliente.desativar" in acoes


def test_pagina_de_consentimento(ambiente):
    cliente, _ = ambiente
    r = cliente.get("/portal/autorizar?pedido=abc")
    assert r.status_code == 200 and "autorizar.js" in r.text and r.headers["cache-control"] == "no-store"
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert cliente.get("/api/v1/oauth/pedido?pedido=abc").status_code == 401
    _entrar(cliente)
    assert cliente.get("/api/v1/oauth/pedido?pedido=nao-existe").status_code == 404
    assert cliente.post("/api/v1/oauth/decidir", content="pedido=x&aprovar=1",
                        headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 415


def test_fluxo_oauth_conexao_e_revogacao(ambiente):
    from urllib.parse import parse_qs, urlparse
    cliente, base = ambiente
    _entrar(cliente)
    base.salvar_oauth_cliente("claude-teste", "Claude de teste", [REDIRECT])
    verificador, desafio = _pkce()
    pedido = _pedir_autorizacao(cliente, desafio)
    p = cliente.get("/api/v1/oauth/pedido", params={"pedido": pedido}).json()
    assert p["cliente_nome"] == "Claude de teste" and p["usuario"]["email"] == "ana@exemplo.com"
    assert [c["cofre"] for c in p["cofres"]] == ["administrativo"]
    destino = cliente.post("/api/v1/oauth/decidir", json={"pedido": pedido, "aprovar": True}).json()["redirect"]
    q = parse_qs(urlparse(destino).query)
    assert destino.startswith(REDIRECT) and q["state"] == ["xyz"]
    # o pedido não pode ser usado duas vezes
    assert cliente.post("/api/v1/oauth/decidir", json={"pedido": pedido, "aprovar": True}).status_code == 404
    r = cliente.post("/token", data={"grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": REDIRECT,
                                     "client_id": "claude-teste", "code_verifier": verificador})
    assert r.status_code == 200, r.text
    conexoes = cliente.get("/api/v1/conexoes").json()
    assert len(conexoes) == 1 and conexoes[0]["client_id"] == "claude-teste" and conexoes[0]["ativo"]
    assert base.conexoes("ana@exemplo.com")[0]["ativo"]
    assert cliente.delete("/api/v1/conexoes/" + str(conexoes[0]["id"])).status_code == 200
    assert not cliente.get("/api/v1/conexoes").json()[0]["ativo"]


def test_negar_devolve_access_denied(ambiente):
    from urllib.parse import parse_qs, urlparse
    cliente, base = ambiente
    _entrar(cliente)
    base.salvar_oauth_cliente("claude-teste", "Claude", [REDIRECT])
    pedido = _pedir_autorizacao(cliente, _pkce()[1])
    destino = cliente.post("/api/v1/oauth/decidir", json={"pedido": pedido, "aprovar": False}).json()["redirect"]
    assert parse_qs(urlparse(destino).query)["error"] == ["access_denied"]
    assert cliente.get("/api/v1/conexoes").json() == []


def test_membro_so_revoga_as_proprias_conexoes(ambiente):
    cliente, base = ambiente
    _entrar_admin(cliente)
    base.salvar_oauth_cliente("claude-teste", "Claude", [REDIRECT])
    pedido = _pedir_autorizacao(cliente, _pkce()[1])
    cliente.post("/api/v1/oauth/decidir", json={"pedido": pedido, "aprovar": True})
    conexoes = cliente.get("/api/v1/admin/conexoes").json()
    _novo_usuario(cliente, "bia@exemplo.com")
    cliente.delete("/api/v1/sessao")
    cliente.post("/api/v1/sessao", json={"email": "bia@exemplo.com", "senha": "outra-senha-123"})
    for c in conexoes:
        assert cliente.delete("/api/v1/conexoes/" + str(c["id"])).status_code == 404
