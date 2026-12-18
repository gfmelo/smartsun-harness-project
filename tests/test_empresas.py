"""Empresas licenciadas (v0.10): só elas movimentam informações; vendedores nunca são bloqueados."""

import asyncio
from pathlib import Path

import pytest

from foton.base import Base
from foton.config import Config
from foton.embeddings import HashEmbedder
from foton.empresas import EmpresaNaoLicenciada, cnpj_valido, formatar_cnpj, mensagem_licenca
from foton.ingestao import ingerir_pasta
from foton.servidor import criar_servidor

# CNPJs de teste com dígitos verificadores corretos (não são de empresas reais)
CNPJ_A = "11.222.333/0001-81"
CNPJ_B = "11.444.777/0001-61"
CONTATO = "(00) 00000-0000"
MSG = "Esta empresa não foi licenciada, entre em contato com o time de desenvolvimento pelo " + CONTATO

TEXTO = "Aprendizado de teste com tamanho suficiente para passar."


@pytest.fixture
def base(tmp_path: Path) -> Base:
    return Base(tmp_path / "e.db", HashEmbedder())


def _fn(base, **cfg):
    mcp = criar_servidor(Config(modelo_embeddings="hash", licenca_contato=CONTATO, **cfg), base)
    return {t.name: t.fn for t in mcp._tool_manager.list_tools()}


def test_cnpj():
    assert cnpj_valido(CNPJ_A) and cnpj_valido("11222333000181")
    assert not cnpj_valido("11.222.333/0001-82") and not cnpj_valido("00000000000000") and not cnpj_valido("123")
    assert formatar_cnpj("11222333000181") == CNPJ_A


def test_mensagem():
    assert mensagem_licenca(CONTATO) == MSG
    assert mensagem_licenca("") == "Esta empresa não foi licenciada, entre em contato com o time de desenvolvimento"


def test_cadastro(base):
    a = base.salvar_empresa(CNPJ_A, "Empresa Alfa Energia SPE Ltda", "Alfa")
    assert a["cnpj"] == "11222333000181" and a["apelido"] == "alfa"
    with pytest.raises(ValueError):
        base.salvar_empresa("11.222.333/0001-82", "Errada Ltda")
    with pytest.raises(ValueError):
        base.salvar_empresa(CNPJ_B, "Beta Ltda", "alfa")  # apelido repetido
    for chave in (CNPJ_A, "11222333000181", "alfa", "EMPRESA ALFA ENERGIA SPE LTDA"):
        assert base.empresa(chave)["cnpj"] == "11222333000181"
    assert base.empresa("gama") is None
    assert base.desativar_empresa(CNPJ_A) and not base.desativar_empresa(CNPJ_A)


def test_resolver(base):
    # cadastro vazio: regra desligada
    assert base.resolver_empresa(None, cofre="administrativo") is None
    base.salvar_empresa(CNPJ_A, "Empresa Alfa Energia SPE Ltda", "alfa")
    assert base.resolver_empresa("alfa", cofre="administrativo") == "11222333000181"
    for pedido in (None, "", "Empresa Gama", CNPJ_B):
        with pytest.raises(EmpresaNaoLicenciada, match="não foi licenciada"):
            base.resolver_empresa(pedido, cofre="administrativo", setor="financeiro", contato=CONTATO)
    # vendedores: o cofre comercial nunca bloqueia (com ou sem empresa, licenciada ou não)
    assert base.resolver_empresa(None, cofre="comercial") is None
    assert base.resolver_empresa("Cliente Qualquer", cofre="comercial", setor="vendas") is None
    assert base.resolver_empresa("alfa", cofre="comercial") == "11222333000181"
    # empresa desativada perde o direito, mas o cadastro não volta a ficar "vazio"
    base.desativar_empresa(CNPJ_A)
    with pytest.raises(EmpresaNaoLicenciada):
        base.resolver_empresa("alfa", cofre="administrativo")


def test_mcp_grava_so_empresa_licenciada(base):
    fn = _fn(base)
    args = dict(titulo="Pagamento em feriado", conteudo=TEXTO, setor="financeiro", ctx=None)
    # sem empresas cadastradas, tudo como antes
    assert fn["gravar_aprendizado"](**args)["status"] == "pendente"
    base.salvar_empresa(CNPJ_A, "Empresa Alfa Energia SPE Ltda", "alfa")

    r = fn["gravar_aprendizado"](**{**args, "titulo": "Outro título"})
    assert r["ok"] is False and MSG in r["erro"]
    r = fn["gravar_aprendizado"](**{**args, "titulo": "De fora", "empresa": "Empresa Gama Ltda"})
    assert r["ok"] is False and MSG in r["erro"]
    r = fn["propor_documento"](titulo="Rotina de teste", conteudo=TEXTO * 3, setor="financeiro", empresa=CNPJ_B, ctx=None)
    assert r["ok"] is False and MSG in r["erro"]

    ok = fn["gravar_aprendizado"](**{**args, "titulo": "Da empresa Alfa", "empresa": "alfa"})
    assert ok["empresa"] == "11222333000181"
    doc = base.obter(ok["documento_id"])[0]
    assert doc.empresa == "11222333000181"
    # só o que foi aceito entrou na base
    assert len(base.listar(origem="aprendizado")) == 2

    # vendedor: comercial entra sem empresa
    v = fn["gravar_aprendizado"](**{**args, "titulo": "Visita ao cliente", "setor": "vendas", "cofre": "comercial"})
    assert v["status"] == "pendente" and v["empresa"] is None

    lista = fn["listar_empresas"](ctx=None)
    assert [e["razao_social"] for e in lista["empresas"]] == ["Empresa Alfa Energia SPE Ltda"]
    assert lista["aviso"] == MSG and "comercial" in lista["isentas_da_regra"]


def test_ingestao_com_cabecalho_empresa(base, tmp_path):
    base.salvar_empresa(CNPJ_A, "Empresa Alfa Energia SPE Ltda", "alfa")
    raiz = tmp_path / "c"
    (raiz / "administrativo" / "financeiro").mkdir(parents=True)
    (raiz / "comercial" / "vendas").mkdir(parents=True)
    f = raiz / "administrativo" / "financeiro"
    (f / "ok.md").write_text("---\nempresa: Alfa\n---\n# Rotina da Alfa\n\nTexto da rotina da Alfa.", encoding="utf-8")
    (f / "fora.md").write_text("---\nempresa: Gama\n---\n# Rotina da Gama\n\nTexto da rotina.", encoding="utf-8")
    (f / "sem.md").write_text("# Sem empresa\n\nTexto sem empresa nenhuma.", encoding="utf-8")
    (raiz / "comercial" / "vendas" / "v.md").write_text("# Venda\n\nTexto do vendedor.", encoding="utf-8")
    (raiz / "administrativo" / "regra.md").write_text("---\nescopo: grupo\n---\n# Regra\n\nRegra do grupo.", encoding="utf-8")
    rel = ingerir_pasta(base, raiz, contato=CONTATO)
    assert sorted(rel.novos_ou_alterados) == ["administrativo/financeiro/ok.md", "administrativo/regra.md", "comercial/vendas/v.md"]
    assert set(rel.erros) == {"administrativo/financeiro/fora.md", "administrativo/financeiro/sem.md"}
    assert all(MSG in e for e in rel.erros.values())
    assert {d.titulo: d.empresa for d in base.listar()} == {"Rotina da Alfa": "11222333000181", "Venda": None, "Regra": None}
