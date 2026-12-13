import asyncio
from pathlib import Path

import pytest

from foton.base import STATUS_APROVADO, Base
from foton.config import Config
from foton.embeddings import HashEmbedder
from foton.ingestao import ingerir_pasta
from foton.servidor import criar_servidor
from foton.trechos import dividir

ROTINA = """# Conciliação bancária

## Quando
Toda segunda-feira, com os extratos do Bradesco e do Santander.

## Passo a passo
Baixar o extrato OFX do Bradesco. Importar no Omie. Conferir lançamento a lançamento.

## Regras e exceções
Nunca dar baixa em título sem aprovação do financeiro. Tarifas bancárias vão para a conta 4.1.2.
"""


@pytest.fixture
def base(tmp_path: Path) -> Base:
    return Base(tmp_path / "t.db", HashEmbedder())


@pytest.fixture
def pasta(tmp_path: Path) -> Path:
    d = tmp_path / "conhecimento" / "administrativo"
    d.mkdir(parents=True)
    (d / "conciliacao.md").write_text(ROTINA, encoding="utf-8")
    (d / "folha.txt").write_text("Folha de pagamento\n\nA folha fecha no dia 25. Enviar para a contabilidade.", encoding="utf-8")
    return tmp_path / "conhecimento"


def test_dividir_preserva_secoes():
    trechos = dividir(ROTINA, tamanho=200, sobreposicao=20)
    secoes = {t.secao for t in trechos}
    assert "Conciliação bancária > Regras e exceções" in secoes


def test_dividir_texto_longo():
    texto = "# T\n\n" + "\n\n".join("palavra " * 40 for _ in range(10))
    trechos = dividir(texto, tamanho=500, sobreposicao=50)
    assert len(trechos) > 1
    assert all(len(t.texto) <= 600 for t in trechos)


def test_ingestao_e_busca(base, pasta):
    rel = ingerir_pasta(base, pasta)
    assert len(rel.novos_ou_alterados) == 2 and not rel.erros
    res = base.buscar("tarifas bancárias conta contábil", limite=3)
    assert res and res[0].titulo == "Conciliação bancária"
    assert res[0].setor == "administrativo"
    # busca sem acento acha texto com acento (FTS remove diacríticos)
    assert base.buscar("conciliacao", limite=1)[0].titulo == "Conciliação bancária"


def test_ingestao_incremental_e_remocao(base, pasta):
    ingerir_pasta(base, pasta)
    rel = ingerir_pasta(base, pasta)
    assert len(rel.sem_mudanca) == 2 and not rel.novos_ou_alterados
    (pasta / "administrativo" / "folha.txt").unlink()
    rel = ingerir_pasta(base, pasta)
    assert rel.removidos == ["administrativo/folha.txt"]
    assert not base.buscar("folha de pagamento dia 25", setor="administrativo", limite=5) or all(
        r.titulo != "Folha de pagamento" for r in base.buscar("folha de pagamento dia 25")
    )


def test_modelo_diferente_e_recusado(tmp_path):
    Base(tmp_path / "x.db", HashEmbedder())
    outro = HashEmbedder(dimensao=128)
    outro.nome = "outro"
    with pytest.raises(RuntimeError):
        Base(tmp_path / "x.db", outro)


def _chamar(mcp, nome, args):
    res = asyncio.run(mcp.call_tool(nome, args))
    return res


def test_ferramentas_mcp(base, pasta):
    ingerir_pasta(base, pasta)
    mcp = criar_servidor(Config(modelo_embeddings="hash"), base)
    nomes = {t.name for t in asyncio.run(mcp.list_tools())}
    assert nomes == {"buscar_conhecimento", "ler_documento", "listar_documentos", "gravar_aprendizado"}

    _chamar(mcp, "gravar_aprendizado", {
        "titulo": "Tarifa do Santander em dezembro",
        "conteudo": "Em dezembro o Santander cobra tarifa extra de pacote; lançar também na conta 4.1.2.",
        "fonte": "teste",
    })
    pend = base.listar(origem="aprendizado")
    assert len(pend) == 1 and pend[0].status == "pendente" and pend[0].autor == "local"

    achados = base.buscar("tarifa Santander dezembro", limite=5)
    assert any(r.origem == "aprendizado" for r in achados)
    so_aprovados = base.buscar("tarifa Santander dezembro", limite=5, status_aceitos=(STATUS_APROVADO,))
    assert all(r.origem != "aprendizado" for r in so_aprovados)

    base.definir_status(pend[0].id, "rejeitado")
    assert all(r.origem != "aprendizado" for r in base.buscar("tarifa Santander dezembro", limite=5))


def test_gravar_aprendizado_valida(base):
    mcp = criar_servidor(Config(modelo_embeddings="hash"), base)
    with pytest.raises(Exception):
        _chamar(mcp, "gravar_aprendizado", {"titulo": "x", "conteudo": "curto"})


def test_cabecalho_yaml(base, tmp_path):
    d = tmp_path / "k" / "outros"
    d.mkdir(parents=True)
    (d / "r.md").write_text(
        '---\nid: "financeiro-x"\ntitulo: "Contas a pagar diário"\nsetor: "financeiro"\n'
        'palavras_chave: ["boleto", "pagamento"]\n---\n\n# Contas a pagar\n\n## Passo a passo\nConferir boletos no Bradesco.\n',
        encoding="utf-8",
    )
    (d / "_rascunho.md").write_text("# ignorar\n\ntexto", encoding="utf-8")
    rel = ingerir_pasta(base, tmp_path / "k")
    assert rel.novos_ou_alterados == ["outros/r.md"]
    doc = base.listar()[0]
    assert doc.titulo == "Contas a pagar diário" and doc.setor == "financeiro" and doc.tags == ["boleto", "pagamento"]
    assert all("titulo:" not in r.texto for r in base.buscar("boletos Bradesco titulo setor", limite=5))
