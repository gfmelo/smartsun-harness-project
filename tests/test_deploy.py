"""Preparação do deploy (v0.4): registro OAuth com aprovação do admin, limpeza do banco,
configuração lida do ambiente e diagnóstico."""

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from foton.base import Base
from foton.cli import diagnostico
from foton.config import Config
from foton.embeddings import HashEmbedder
from foton.portal import hash_senha
from foton.servidor import criar_app_http

REDIRECT = "http://localhost:6274/oauth/callback"


def _app(tmp_path: Path, modo: str):
    base = Base(tmp_path / "d.db", HashEmbedder())
    base.salvar_usuario("adm@exemplo.com", "Adm", hash_senha("senha-admin-123"), papel="admin")
    config = Config(modelo_embeddings="hash", url_publica="https://foton.teste", hosts_permitidos=["foton.teste"],
                    oauth_registro=modo)
    return base, TestClient(criar_app_http(config, base), base_url="https://foton.teste")


def _registrar(cliente):
    return cliente.post("/register", json={"client_name": "OpenBot", "redirect_uris": [REDIRECT],
                                           "token_endpoint_auth_method": "none",
                                           "grant_types": ["authorization_code", "refresh_token"],
                                           "response_types": ["code"]})


def _authorize(cliente, client_id):
    return cliente.get("/authorize", params={
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT, "state": "s",
        "code_challenge": "x" * 43, "code_challenge_method": "S256"}, follow_redirects=False)


def test_registro_fechado_por_padrao(tmp_path, monkeypatch):
    for v in ("FOTON_OAUTH_REGISTRO", "FOTON_OAUTH_REGISTRO_ABERTO"):
        monkeypatch.delenv(v, raising=False)
    assert Config.do_ambiente().oauth_registro == "fechado"
    monkeypatch.setenv("FOTON_OAUTH_REGISTRO_ABERTO", "true")  # nome antigo (v0.3) continua valendo
    assert Config.do_ambiente().oauth_registro == "aberto"
    monkeypatch.setenv("FOTON_OAUTH_REGISTRO", "aprovacao")
    assert Config.do_ambiente().oauth_registro == "aprovacao"
    monkeypatch.setenv("FOTON_OAUTH_REGISTRO", "qualquer")
    with pytest.raises(ValueError):
        Config.do_ambiente()

    base, app = _app(tmp_path, "fechado")
    with app as cliente:
        assert _registrar(cliente).status_code in (400, 404)
    assert base.oauth_clientes() == []


def test_registro_com_aprovacao_do_admin(tmp_path):
    base, app = _app(tmp_path, "aprovacao")
    with app as cliente:
        r = _registrar(cliente)
        assert r.status_code == 201, r.text
        cid = r.json()["client_id"]
        c = base.oauth_cliente(cid)
        assert c["situacao"] == "aguardando" and not c["ativo"] and c["cadastro"] == "automatico"

        # antes da aprovação: página do Fóton explicando, sem pedido de consentimento
        r = _authorize(cliente, cid)
        assert r.status_code == 302 and r.headers["location"] == "https://foton.teste/portal/autorizar?aguardando=1"
        assert base._ler("SELECT COUNT(*) FROM oauth_pedidos")[0][0] == 0

        # admin vê o pedido no portal e aprova
        cliente.post("/api/v1/sessao", json={"email": "adm@exemplo.com", "senha": "senha-admin-123"})
        lista = cliente.get("/api/v1/admin/clientes").json()
        assert lista[0]["client_id"] == cid and lista[0]["situacao"] == "aguardando"
        assert cliente.post(f"/api/v1/admin/clientes/{cid}/aprovar", json={}).status_code == 200
        c = base.oauth_cliente(cid)
        assert c["situacao"] == "ativo" and c["aprovado_por"] == "adm@exemplo.com"
        assert "cliente.aprovar" in [a["acao"] for a in base.auditoria()]

        # depois: segue para a tela de consentimento
        r = _authorize(cliente, cid)
        assert r.status_code == 302 and "/portal/autorizar?pedido=" in r.headers["location"]

        # desativar depois de aprovado não volta a "aguardando"
        assert cliente.post(f"/api/v1/admin/clientes/{cid}/desativar", json={}).status_code == 200
        assert base.oauth_cliente(cid)["situacao"] == "desativado"
        assert _authorize(cliente, cid).status_code == 400


def test_recusar_e_limite_de_aguardando(tmp_path):
    base, app = _app(tmp_path, "aprovacao")
    with app as cliente:
        cid = _registrar(cliente).json()["client_id"]
        cliente.post("/api/v1/sessao", json={"email": "adm@exemplo.com", "senha": "senha-admin-123"})
        assert cliente.post(f"/api/v1/admin/clientes/{cid}/desativar", json={}).status_code == 200
        assert base.oauth_cliente(cid) is None  # recusado = apagado
        for i in range(20):
            base.registrar_oauth_cliente(f"app-{i:02d}", f"X{i}", [REDIRECT], aguardar_aprovacao=True)
        assert _registrar(cliente).status_code == 400
    with pytest.raises(ValueError):  # não sobrescreve cliente existente
        base.registrar_oauth_cliente("app-00", "Outro", [REDIRECT], aguardar_aprovacao=False)


def test_registro_aberto_libera_na_hora(tmp_path):
    base, app = _app(tmp_path, "aberto")
    with app as cliente:
        cid = _registrar(cliente).json()["client_id"]
        assert base.oauth_cliente(cid)["situacao"] == "ativo"
        assert "/portal/autorizar?pedido=" in _authorize(cliente, cid).headers["location"]


def test_limpeza(tmp_path):
    base = Base(tmp_path / "l.db", HashEmbedder())
    base.salvar_usuario("a@x.com", "A", "x")
    base.salvar_oauth_cliente("app-ok", "App", [REDIRECT])
    cx = base.oauth_criar_conexao("app-ok", "a@x.com", ["conhecimento:ler"], None)
    vivo = base.oauth_emitir(cx, "access", int(time.time()) + 600)
    base.oauth_emitir(cx, "access", int(time.time()) - 10)          # vencido
    revogado = base.oauth_emitir(cx, "refresh", int(time.time()) + 600)
    base.oauth_revogar_token(revogado)
    base.oauth_emitir(cx, "refresh", None)                           # sem expiração: fica
    base.registrar_oauth_cliente("app-velho", "Velho", [REDIRECT], aguardar_aprovacao=True)
    base.registrar_oauth_cliente("app-novo", "Novo", [REDIRECT], aguardar_aprovacao=True)
    base.auditar("cli", "teste.novo")
    base.auditar("cli", "teste.velho")
    velho = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat(timespec="seconds")
    with base._escrita as db:
        db.execute("UPDATE auditoria SET quando=? WHERE acao='teste.velho'", (velho,))
        db.execute("UPDATE oauth_clientes SET criado_em=? WHERE client_id='app-velho'", (velho,))

    r = base.limpar(auditoria_dias=365)
    assert r["oauth_tokens"] == 2 and r["auditoria"] == 1 and r["oauth_clientes"] == 1
    assert base.oauth_token(vivo, "access") is not None
    assert base.oauth_cliente("app-velho") is None and base.oauth_cliente("app-novo") is not None
    assert [a["acao"] for a in base.auditoria()] == ["teste.novo"]
    assert base.limpar(auditoria_dias=0)["auditoria"] == 0  # 0 = guarda para sempre


def test_diagnostico_aponta_riscos():
    prod = Config(url_publica="https://foton.exemplo.com.br",
                  hosts_permitidos=["foton.exemplo.com.br", "127.0.0.1:*"], oauth_registro="aprovacao")
    assert [a for a in diagnostico(prod) if a.startswith("ATENÇÃO")] == []
    ruim = Config(modelo_embeddings="hash", cookie_seguro=False, oauth_registro="aberto")
    alertas = " ".join(diagnostico(ruim))
    assert "FOTON_COOKIE_SEGURO" in alertas and "FOTON_OAUTH_REGISTRO" in alertas
    assert "FOTON_URL_PUBLICA" in alertas and "FOTON_HOSTS_PERMITIDOS" in alertas


def test_modelo_offline_sem_cache_nao_baixa(tmp_path, monkeypatch):
    from foton.embeddings import criar_embedder

    monkeypatch.setenv("FASTEMBED_CACHE_PATH", str(tmp_path / "cache"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")  # garantia extra: o teste nunca usa rede
    with pytest.raises(RuntimeError, match="FOTON_MODELO_OFFLINE"):
        criar_embedder("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", offline=True)


def test_banco_da_v03_ganha_colunas_de_aprovacao(tmp_path):
    import sqlite3

    caminho = tmp_path / "v03.db"
    Base(caminho, HashEmbedder()).fechar()
    db = sqlite3.connect(caminho)
    db.execute("ALTER TABLE oauth_clientes DROP COLUMN aprovado_em")
    db.execute("ALTER TABLE oauth_clientes DROP COLUMN aprovado_por")
    db.execute("INSERT INTO oauth_clientes(client_id, nome, redirect_uris, ativo, criado_em, cadastro) "
               "VALUES ('openbot-antigo', 'OpenBot', '[\"http://localhost:1/cb\"]', 1, '2026-12-13T00:00:00+00:00', 'automatico')")
    db.commit()
    db.close()
    base = Base(caminho, HashEmbedder())
    c = base.oauth_cliente("openbot-antigo")
    assert c["situacao"] == "ativo" and c["aprovado_em"] is None  # quem já estava ativo continua ativo


def test_openbot_registra_de_novo_a_cada_login(tmp_path):
    """O OpenBot faz POST /register a cada Sign in e não guarda o client_id: a aprovação
    do admin precisa continuar valendo (cliente equivalente é reaproveitado)."""
    base, app = _app(tmp_path, "aprovacao")
    with app as cliente:
        primeiro = _registrar(cliente).json()["client_id"]
        segundo = _registrar(cliente).json()["client_id"]
        assert segundo == primeiro and len(base.oauth_clientes()) == 1  # aguardando: não acumula pedidos
        base.aprovar_oauth_cliente(primeiro, "adm@exemplo.com")
        r = cliente.post("/register", json={"client_name": "OpenBot",
                                            "redirect_uris": [REDIRECT.replace("localhost", "127.0.0.1")],
                                            "token_endpoint_auth_method": "none",
                                            "grant_types": ["authorization_code", "refresh_token"],
                                            "response_types": ["code"]})
        assert r.status_code == 201 and r.json()["client_id"] == primeiro
        c = base.oauth_cliente(primeiro)
        assert c["situacao"] == "ativo" and len(c["redirect_uris"]) == 2
        assert "/portal/autorizar?pedido=" in _authorize(cliente, primeiro).headers["location"]
        # outro nome = outro aplicativo; desativado não é reaproveitado
        outro = cliente.post("/register", json={"client_name": "Outro", "redirect_uris": [REDIRECT],
                                                "token_endpoint_auth_method": "none",
                                                "grant_types": ["authorization_code"], "response_types": ["code"]})
        assert outro.json()["client_id"] != primeiro
        base.desativar_oauth_cliente(primeiro)
        assert _registrar(cliente).json()["client_id"] != primeiro
        assert cliente.get("/health").json()["ok"] is True
