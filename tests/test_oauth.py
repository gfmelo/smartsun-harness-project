"""Fluxo OAuth completo: /authorize -> consentimento -> /token -> /mcp -> refresh -> revogação."""

import base64
import hashlib
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from starlette.testclient import TestClient

from foton.base import Base
from foton.config import Config, ler_tokens
from foton.embeddings import HashEmbedder
from foton.servidor import criar_app_http
from foton.trechos import dividir

REDIRECT = "http://localhost:8767/callback"


@pytest.fixture
def ambiente(tmp_path: Path):
    base = Base(tmp_path / "o.db", HashEmbedder())
    texto = "# Contas a pagar\n\n## Passo a passo\nPagar boletos autorizados no Bradesco e dar baixa no Omie."
    base.salvar_documento(caminho="a.md", titulo="Contas a pagar", conteudo=texto, trechos=dividir(texto),
                          cofre="administrativo", setor="financeiro", atribuicao="contas-a-pagar")
    base.salvar_documento(caminho="c.md", titulo="Proposta", conteudo="# Proposta\n\nTexto comercial de propostas.",
                          trechos=dividir("# Proposta\n\nTexto comercial de propostas."), cofre="comercial", setor="vendas")
    base.salvar_usuario("admin@x.com", "Admin", "x")  # primeiro usuário: admin
    base.salvar_usuario("renata@x.com", "Renata", "x", acesso=["administrativo/financeiro/contas-a-pagar"])
    base.salvar_oauth_cliente("foton-claude-code", "Claude Code", [REDIRECT])
    config = Config(modelo_embeddings="hash", url_publica="https://foton.teste", tokens=ler_tokens("legado:tok-legado"), mcp_acesso="aberto",
                    hosts_permitidos=["foton.teste"])
    with TestClient(criar_app_http(config, base), base_url="https://foton.teste") as cliente:
        yield cliente, base


def _pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _login_oauth(cliente, base, email, escopos="conhecimento:ler conhecimento:propor", aprovar=True):
    verifier, challenge = _pkce()
    r = cliente.get("/authorize", params={
        "response_type": "code", "client_id": "foton-claude-code", "redirect_uri": REDIRECT,
        "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz", "scope": escopos,
    }, follow_redirects=False)
    assert r.status_code == 302, r.text
    destino = urlparse(r.headers["location"])
    assert destino.path == "/portal/autorizar"
    pedido = parse_qs(destino.query)["pedido"][0]
    info = base.oauth_pedido(pedido)
    assert info["cliente_nome"] == "Claude Code" and "conhecimento:ler" in info["escopos"]
    volta = parse_qs(urlparse(base.oauth_decidir(pedido, email, aprovar)).query)
    assert volta["state"] == ["xyz"]
    if not aprovar:
        return volta
    r = cliente.post("/token", data={
        "grant_type": "authorization_code", "code": volta["code"][0], "redirect_uri": REDIRECT,
        "client_id": "foton-claude-code", "code_verifier": verifier,
    })
    assert r.status_code == 200, r.text
    return r.json() | {"_code": volta["code"][0], "_verifier": verifier}


def _mcp(cliente, token, metodo, params=None, sessao=None):
    h = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream",
         "Content-Type": "application/json", "MCP-Protocol-Version": "2025-06-18"}
    if sessao:
        h["mcp-session-id"] = sessao
    corpo = {"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params or {}}
    return cliente.post("/mcp", json=corpo, headers=h)


def _ferramenta(cliente, token, nome, args):
    r = _mcp(cliente, token, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                             "clientInfo": {"name": "t", "version": "1"}})
    assert r.status_code == 200, r.text
    sessao = r.headers.get("mcp-session-id")
    _mcp(cliente, token, "notifications/initialized", sessao=sessao)
    r = _mcp(cliente, token, "tools/call", {"name": nome, "arguments": args}, sessao)
    assert r.status_code == 200, r.text
    import json
    texto = r.text
    linha = next(l for l in texto.splitlines() if l.startswith("data:")) if "data:" in texto else texto
    return json.loads(linha.removeprefix("data:").strip())["result"]


def test_metadados_e_401(ambiente):
    cliente, _ = ambiente
    meta = cliente.get("/.well-known/oauth-authorization-server").json()
    assert meta["authorization_endpoint"] == "https://foton.teste/authorize"
    assert "S256" in meta["code_challenge_methods_supported"]
    assert "none" in meta["token_endpoint_auth_methods_supported"]  # clientes públicos (PKCE)
    r = cliente.post("/mcp", json={})
    assert r.status_code == 401 and "resource_metadata" in r.headers.get("www-authenticate", "")


def test_fluxo_completo_e_escopo_de_gravacao(ambiente):
    cliente, base = ambiente
    tok = _login_oauth(cliente, base, "renata@x.com")
    assert tok["expires_in"] == 600 and tok["refresh_token"].startswith("ftr_")

    ident = _ferramenta(cliente, tok["access_token"], "identidade", {})
    dados = ident["structuredContent"]
    assert dados["dono"] == "renata@x.com" and dados["gravacao"] == ["administrativo/financeiro/contas-a-pagar"]

    # lê o cofre inteiro, mas não outro cofre
    res = _ferramenta(cliente, tok["access_token"], "buscar_conhecimento", {"pergunta": "proposta comercial boletos"})
    assert {r["cofre"] for r in res["structuredContent"]["result"]} == {"administrativo"}

    # grava só na própria atribuição
    ok = _ferramenta(cliente, tok["access_token"], "gravar_aprendizado", {
        "titulo": "Boleto vencido", "conteudo": "Boleto vencido do Bradesco precisa de juros recalculados.",
        "setor": "financeiro", "atribuicao": "contas-a-pagar"})
    assert not ok.get("isError") and ok["structuredContent"]["autor"] == "Claude Code (renata@x.com)"
    erro = _ferramenta(cliente, tok["access_token"], "gravar_aprendizado", {
        "titulo": "Nota fiscal", "conteudo": "Regra fiscal qualquer com tamanho suficiente.", "setor": "fiscal",
        "atribuicao": "entrada-de-notas"})
    assert erro["structuredContent"]["ok"] is False and erro["structuredContent"]["o_que_fazer"]

    # código é de uso único
    r = cliente.post("/token", data={"grant_type": "authorization_code", "code": tok["_code"],
                                     "redirect_uri": REDIRECT, "client_id": "foton-claude-code",
                                     "code_verifier": tok["_verifier"]})
    assert r.status_code == 400

    # refresh com rotação: o refresh antigo deixa de valer
    r = cliente.post("/token", data={"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                     "client_id": "foton-claude-code"})
    assert r.status_code == 200, r.text
    novo = r.json()
    r = cliente.post("/token", data={"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                     "client_id": "foton-claude-code"})
    assert r.status_code == 400

    # revogar a conexão derruba o access novo
    cx = base.conexoes("renata@x.com")
    assert len(cx) == 1 and cx[0]["ativo"]
    assert base.revogar_conexao(cx[0]["id"], email="renata@x.com")
    assert _mcp(cliente, novo["access_token"], "initialize").status_code == 401


def test_negar_desativar_e_pkce(ambiente):
    cliente, base = ambiente
    assert _login_oauth(cliente, base, "renata@x.com", aprovar=False)["error"] == ["access_denied"]

    tok = _login_oauth(cliente, base, "renata@x.com", escopos="conhecimento:ler")
    erro = _ferramenta(cliente, tok["access_token"], "gravar_aprendizado", {
        "titulo": "Sem escopo", "conteudo": "Não deveria gravar sem conhecimento:propor.", "setor": "financeiro",
        "atribuicao": "contas-a-pagar"})
    assert erro.get("isError")

    base.desativar_usuario("renata@x.com")
    assert _mcp(cliente, tok["access_token"], "initialize").status_code == 401

    # verifier errado não troca o código
    verifier, challenge = _pkce()
    r = cliente.get("/authorize", params={"response_type": "code", "client_id": "foton-claude-code",
                                          "redirect_uri": REDIRECT, "code_challenge": challenge,
                                          "code_challenge_method": "S256", "state": "s"}, follow_redirects=False)
    pedido = parse_qs(urlparse(r.headers["location"]).query)["pedido"][0]
    code = parse_qs(urlparse(base.oauth_decidir(pedido, "admin@x.com", True)).query)["code"][0]
    r = cliente.post("/token", data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
                                     "client_id": "foton-claude-code", "code_verifier": "errado" * 8})
    assert r.status_code == 400


def test_cliente_desconhecido_e_legado(ambiente):
    cliente, base = ambiente
    r = cliente.get("/authorize", params={"response_type": "code", "client_id": "nao-existe",
                                          "redirect_uri": REDIRECT, "code_challenge": "x" * 43,
                                          "code_challenge_method": "S256"}, follow_redirects=False)
    assert r.status_code == 400
    # token legado do .env continua aceito
    ident = _ferramenta(cliente, "tok-legado", "identidade", {})
    assert ident["structuredContent"]["agente"] == "legado"


def test_ultimo_admin(ambiente):
    _, base = ambiente
    with pytest.raises(ValueError):
        base.atualizar_usuario("admin@x.com", papel="membro")
    assert base.usuario("renata@x.com")["papel"] == "membro"
    assert base.usuario("admin@x.com")["acesso"] is None


def test_cadastro_automatico_marcado(ambiente):
    cliente, base = ambiente
    assert base.oauth_cliente("foton-claude-code")["cadastro"] == "admin"
    base.salvar_oauth_cliente("openbot-x", "OpenBot", [REDIRECT], cadastro="automatico")
    assert base.oauth_cliente("openbot-x")["cadastro"] == "automatico"
    verifier, challenge = _pkce()
    r = cliente.get("/authorize", params={"response_type": "code", "client_id": "openbot-x", "redirect_uri": REDIRECT,
                                          "code_challenge": challenge, "code_challenge_method": "S256",
                                          "resource": "https://foton.teste/mcp"}, follow_redirects=False)
    pedido = parse_qs(urlparse(r.headers["location"]).query)["pedido"][0]
    info = base.oauth_pedido(pedido)
    assert info["cadastro"] == "automatico" and info["resource"] == "https://foton.teste/mcp"
