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
    base.salvar_usuario("ana@exemplo.com", "Ana", hash_senha("senha-forte-123"), ["administrativo"])
    (tmp_path / "estrutura.yaml").write_text(ESTRUTURA, encoding="utf-8")
    config = Config(modelo_embeddings="hash", tokens=ler_tokens("grok:tok-bot:administrativo"),
                    estrutura=tmp_path / "estrutura.yaml")
    with TestClient(criar_app_http(config, base), base_url="https://foton.teste") as cliente:
        yield cliente, base


def _entrar(cliente, senha="senha-forte-123"):
    return cliente.post("/api/v1/sessao", json={"email": "ANA@exemplo.com", "senha": senha})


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
    # o token de bot não abre o portal, e o cookie não abre o MCP
    assert cliente.get("/api/v1/eu", headers={"Authorization": "Bearer tok-bot"}).status_code == 401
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
