"""Permissões por usuário (v0.9): uma flag por área, criar bot só com permissão, sem escalada."""

import sqlite3

import pytest

from foton.base import Base
from foton.embeddings import HashEmbedder
from foton import permissoes
from foton.permissoes import PADRAO_MEMBRO, TODAS
from foton.portal import hash_senha

from test_bots import DEF, DOC, _caminho, _conteudo, _criar_bot, _entrar, _ferramenta, _sair, ambiente  # noqa: F401

ADM = ("adm@exemplo.com", "senha-admin-123")
SENHA = "senha-forte-123"


def _membro(base, email, permissoes=None, acesso=("administrativo/financeiro",)):
    base.salvar_usuario(email, email.split("@")[0].title(), hash_senha(SENHA), acesso=list(acesso),
                        permissoes=permissoes)


# ------------------------------------------------------------------ o gap: membro criando bot
def test_membro_padrao_nao_cria_bot_nem_pelo_portal_nem_pelo_mcp(ambiente):
    cliente, base, _ = ambiente
    _membro(base, "beto@exemplo.com")  # sem permissões escolhidas: padrão de membro
    _entrar(cliente, "beto@exemplo.com", SENHA)
    eu = cliente.get("/api/v1/eu").json()
    assert "bots_criar" not in eu["permissoes"] and set(eu["permissoes"]) == set(PADRAO_MEMBRO)
    r = cliente.post("/api/v1/bots", json={"nome": "Bot do Beto", "consumo": [{"cofre": "administrativo"}],
                                           "definicao": DEF})
    assert r.status_code == 403 and base.bots() == []
    # o que ele já tinha continua: ver a lista de bots e o mapa
    assert cliente.get("/api/v1/bots").status_code == 200
    assert cliente.get("/api/v1/mapa?cofre=administrativo").status_code == 200
    _sair(cliente)
    # um bot dele (cadastrado antes da v0.9) também não consegue submeter bot novo pelo MCP
    _, token = base.criar_bot(chave="bot-qualquer", nome="Bot qualquer", descricao="", dono="beto@exemplo.com",
                              tipo="normal", cliente="openbot", consumo=[{"cofre": "administrativo"}],
                              gravacao=None, definicao=DEF)
    res = _ferramenta(cliente, f"/b/{token}/mcp", "submeter_bot",
                              {"nome": "Filho", "descricao": "Filho", "instrucoes": "x",
                                                                    "consumo": [{"cofre": "administrativo"}]})
    r = _conteudo(res)
    assert r["ok"] is False and "permissão" in r["erro"]
    assert [b["nome"] for b in base.bots()] == ["Bot qualquer"]


def test_admin_tem_todas_e_pode_dar_criar_bots(ambiente):
    cliente, base, _ = ambiente
    _membro(base, "beto@exemplo.com")
    _entrar(cliente, *ADM)
    assert set(cliente.get("/api/v1/eu").json()["permissoes"]) == set(TODAS)
    cat = cliente.get("/api/v1/admin/permissoes").json()
    assert [c["chave"] for c in cat] == list(TODAS)
    assert next(c for c in cat if c["chave"] == "bots_criar")["padrao_membro"] is False
    r = cliente.patch("/api/v1/admin/usuarios/beto@exemplo.com", json={"permissoes": ["bots_criar", "mapa"]})
    assert r.status_code == 200
    # bots_criar traz bots_ver junto
    assert r.json()["permissoes"] == ["mapa", "bots_ver", "bots_criar"]
    assert any(a["acao"] == "usuario.editar" and "permissoes" in (a["detalhes"] or {}) for a in base.auditoria())
    _sair(cliente)
    _entrar(cliente, "beto@exemplo.com", SENHA)
    assert cliente.post("/api/v1/bots", json={"nome": "Bot do Beto", "consumo": [{"cofre": "administrativo"}],
                                              "definicao": DEF}).status_code == 201
    # e perdeu o que não foi marcado
    assert cliente.get("/api/v1/conexoes").status_code == 403
    # permissão inválida é recusada
    _sair(cliente)
    _entrar(cliente, *ADM)
    assert cliente.patch("/api/v1/admin/usuarios/beto@exemplo.com", json={"permissoes": ["tudo"]}).status_code == 400
    # voltar ao padrão (null)
    r = cliente.patch("/api/v1/admin/usuarios/beto@exemplo.com", json={"permissoes": None})
    assert r.json()["permissoes"] is None and set(r.json()["permissoes_efetivas"]) == set(PADRAO_MEMBRO)


# ------------------------------------------------------------------ cada flag fecha a sua área
ROTAS = {
    "mapa": [("GET", "/api/v1/mapa?cofre=administrativo"), ("GET", "/api/v1/busca?q=boleto")],
    "documentacao": [("GET", "/api/v1/skill?cofre=administrativo")],
    "conexoes": [("GET", "/api/v1/conexoes"), ("GET", "/api/v1/oauth/pedido?pedido=x")],
    "bots_ver": [("GET", "/api/v1/bots"), ("GET", "/api/v1/propostas")],
    "bots_editar": [("PATCH", "/api/v1/bots/999999"), ("POST", "/api/v1/bots/999999/url")],
    "bots_criar": [("POST", "/api/v1/bots")],
    "bots_aprovar": [("POST", "/api/v1/propostas/999999/decidir"), ("POST", "/api/v1/bots/999999/recusar")],
    "revisao": [("GET", "/api/v1/revisao")],
    "usuarios": [("GET", "/api/v1/admin/usuarios"), ("GET", "/api/v1/admin/estrutura")],
    "aplicativos": [("GET", "/api/v1/admin/clientes"), ("GET", "/api/v1/admin/conexoes")],
    "auditoria": [("GET", "/api/v1/admin/auditoria")],
    "skills_padrao": [("DELETE", "/api/v1/skills-padrao/criar-bot")],
}


def test_todas_as_flags_tem_rota_testada():
    assert set(ROTAS) == set(TODAS)


@pytest.mark.parametrize("flag", list(ROTAS))
def test_cada_flag_libera_so_a_sua_area(ambiente, flag):
    cliente, base, _ = ambiente
    _membro(base, "sem@exemplo.com", permissoes=[])
    _membro(base, "com@exemplo.com", permissoes=[flag])
    for email, esperado_403 in (("sem@exemplo.com", True), ("com@exemplo.com", False)):
        _entrar(cliente, email, SENHA)
        for metodo, caminho in ROTAS[flag]:
            r = cliente.request(metodo, caminho, json={})
            assert (r.status_code == 403 and "permissão" in r.text) is esperado_403, (email, metodo, caminho, r.text)
        _sair(cliente)


def test_sem_nenhuma_flag_ainda_entra_e_revoga_as_proprias_conexoes(ambiente):
    cliente, base, _ = ambiente
    _membro(base, "sem@exemplo.com", permissoes=[])
    _entrar(cliente, "sem@exemplo.com", SENHA)
    assert cliente.get("/api/v1/eu").json()["permissoes"] == []
    assert cliente.delete("/api/v1/conexoes/999999").status_code == 404  # passa da permissão, conexão não existe


# ------------------------------------------------------------------ gestor de usuários sem ser admin
def test_gestor_de_usuarios_nao_escala(ambiente):
    cliente, base, _ = ambiente
    _membro(base, "gestor@exemplo.com", permissoes=["usuarios", "mapa", "bots_ver"])
    _membro(base, "amplo@exemplo.com", permissoes=None, acesso=("administrativo",))
    _entrar(cliente, "gestor@exemplo.com", SENHA)
    novo = {"email": "novo@exemplo.com", "nome": "Novo", "senha": "senha-nova-1234",
            "acesso": [{"cofre": "administrativo", "setor": "financeiro"}]}
    # não promove a admin
    assert cliente.post("/api/v1/admin/usuarios", json=novo | {"papel": "admin"}).status_code == 403
    # não dá o que não tem (nem pelo padrão de membro, que inclui conexões)
    assert cliente.post("/api/v1/admin/usuarios", json=novo | {"permissoes": ["bots_criar"]}).status_code == 403
    assert cliente.post("/api/v1/admin/usuarios", json=novo).status_code == 403
    # não dá acesso fora do dele
    assert cliente.post("/api/v1/admin/usuarios", json=novo | {"permissoes": ["mapa"],
                        "acesso": [{"cofre": "comercial"}]}).status_code == 403
    assert cliente.post("/api/v1/admin/usuarios", json=novo | {"permissoes": ["mapa"],
                        "acesso": [{"cofre": "administrativo"}]}).status_code == 403
    # dentro do que tem: pode
    assert cliente.post("/api/v1/admin/usuarios", json=novo | {"permissoes": ["mapa"]}).status_code == 201
    # não edita admin nem troca a senha de quem tem mais do que ele (para não entrar como a pessoa)
    assert cliente.patch("/api/v1/admin/usuarios/adm@exemplo.com", json={"senha": "outra-senha-123"}).status_code == 403
    assert cliente.patch("/api/v1/admin/usuarios/amplo@exemplo.com", json={"senha": "outra-senha-123"}).status_code == 403
    assert cliente.patch("/api/v1/admin/usuarios/novo@exemplo.com", json={"papel": "admin"}).status_code == 403
    assert cliente.patch("/api/v1/admin/usuarios/novo@exemplo.com",
                         json={"permissoes": ["mapa", "bots_ver"]}).status_code == 200
    # nem a si mesmo
    assert cliente.patch("/api/v1/admin/usuarios/gestor@exemplo.com",
                         json={"permissoes": [*TODAS]}).status_code == 403
    assert base.usuario("adm@exemplo.com")["papel"] == "admin"
    assert "bots_criar" not in base.usuario("gestor@exemplo.com")["permissoes_efetivas"]


# ------------------------------------------------------------------ revisor delegado: só no escopo dele
def test_revisor_delegado_so_revisa_no_proprio_escopo(ambiente):
    cliente, base, _ = ambiente
    _entrar(cliente, *ADM)
    fin = _criar_bot(cliente, nome="Fin", consumo=[{"cofre": "administrativo", "setor": "financeiro"}],
                     gravacao={"cofre": "administrativo", "setor": "financeiro"})
    fis = _criar_bot(cliente, nome="Fis", consumo=[{"cofre": "administrativo", "setor": "fiscal"}],
                     gravacao={"cofre": "administrativo", "setor": "fiscal"})
    d_fin = _conteudo(_ferramenta(cliente, _caminho(fin["url"]) + "/mcp", "gravar_aprendizado", {
        "titulo": "Feriado", "conteudo": "No feriado pagar no próximo dia útil.", "setor": "financeiro"}))["documento_id"]
    d_fis = _conteudo(_ferramenta(cliente, _caminho(fis["url"]) + "/mcp", "gravar_aprendizado", {
        "titulo": "Notas", "conteudo": "Nota sem pedido volta ao fornecedor.", "setor": "fiscal"}))["documento_id"]
    _sair(cliente)
    _membro(base, "rev@exemplo.com", permissoes=["revisao", "mapa"])
    _entrar(cliente, "rev@exemplo.com", SENHA)
    assert [d["id"] for d in cliente.get("/api/v1/revisao").json()] == [d_fin]
    assert cliente.post(f"/api/v1/revisao/{d_fis}/decidir", json={"aprovar": True}).status_code == 403
    assert cliente.post(f"/api/v1/revisao/{d_fin}/decidir", json={"aprovar": True}).status_code == 200
    assert base.obter(d_fis)[0].status == "pendente"


# ------------------------------------------------------------------ migração de banco antigo
def test_banco_antigo_ganha_coluna_e_membros_perdem_so_criar_bot(tmp_path):
    caminho = tmp_path / "antigo.db"
    db = sqlite3.connect(caminho)
    db.executescript("""
        CREATE TABLE usuarios (email TEXT PRIMARY KEY, nome TEXT NOT NULL, senha TEXT NOT NULL, cofres TEXT,
                               ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL,
                               papel TEXT NOT NULL DEFAULT 'membro', acesso TEXT);
        INSERT INTO usuarios VALUES ('adm@exemplo.com', 'Adm', 'x', NULL, 1, '2026-12-01', 'admin', NULL);
        INSERT INTO usuarios VALUES ('ana@exemplo.com', 'Ana', 'x', '["administrativo"]', 1, '2026-12-02', 'membro',
                                     '[{"cofre": "administrativo"}]');
    """)
    db.commit()
    db.close()
    base = Base(caminho, HashEmbedder())
    ana, adm = base.usuario("ana@exemplo.com"), base.usuario("adm@exemplo.com")
    assert ana["acesso"] == [{"cofre": "administrativo"}] and ana["permissoes"] is None
    assert set(ana["permissoes_efetivas"]) == set(PADRAO_MEMBRO) and not permissoes.tem(ana, "bots_criar")
    assert set(adm["permissoes_efetivas"]) == set(TODAS)
    # abrir de novo não quebra
    Base(caminho, HashEmbedder())


def test_desativado_nao_tem_nada():
    assert permissoes.efetivas({"papel": "admin", "ativo": False}) == frozenset()
    assert permissoes.efetivas(None) == frozenset()


# ------------------------------------------------------------------ tirar "Conexões OAuth" derruba o OAuth
def test_sem_conexoes_o_token_oauth_para_de_valer(ambiente):
    from test_bots import _mcp
    from test_oauth import REDIRECT, _login_oauth

    cliente, base, _ = ambiente
    base.salvar_oauth_cliente("foton-claude-code", "Claude Code", [REDIRECT])
    tok = _login_oauth(cliente, base, "ana@exemplo.com")["access_token"]
    _entrar(cliente, *ADM)
    bot = _criar_bot(cliente)
    assert cliente.patch(f"/api/v1/bots/{bot['id']}", json={"oauth_client_id": "foton-claude-code"}).status_code == 200
    assert _conteudo(_ferramenta(cliente, "/mcp", "identidade", {}, token=tok))["dono"] == "ana@exemplo.com"
    assert cliente.patch("/api/v1/admin/usuarios/ana@exemplo.com", json={"permissoes": ["mapa"]}).status_code == 200
    assert _mcp(cliente, "/mcp", "initialize", {}, token=tok).status_code == 401
    assert any(a["acao"] == "mcp.recusado" and "Conexões OAuth" in str(a["detalhes"]) for a in base.auditoria())
