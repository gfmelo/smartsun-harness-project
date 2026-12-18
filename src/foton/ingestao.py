"""Ingestão de documentos de uma pasta para a base.

Convenção (SUPOSIÇÃO): as pastas indicam cofre > setor > atribuição.
    conhecimento/administrativo/financeiro/contas-a-pagar/rotina-diaria.md
        -> cofre "administrativo", setor "financeiro", atribuição "contas-a-pagar"
    Níveis faltando ficam vazios; arquivo solto na raiz vai para o cofre padrão.
    O cabeçalho YAML (cofre:, setor:, atribuicao:) vale mais que as pastas.
Arquivos que começam com "_" (modelos) são ignorados. Arquivos que não mudaram (mesmo hash) são pulados. Arquivos que sumiram
da pasta são removidos da base.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from .base import Base
from .leitores import EXTENSOES, ler_arquivo
from .trechos import dividir

log = logging.getLogger(__name__)


@dataclass
class Relatorio:
    novos_ou_alterados: list[str] = field(default_factory=list)
    sem_mudanca: list[str] = field(default_factory=list)
    removidos: list[str] = field(default_factory=list)
    erros: dict[str, str] = field(default_factory=dict)


def separar_cabecalho(texto: str) -> tuple[dict, str]:
    """Separa o cabeçalho YAML (--- ... ---) do corpo, se houver."""
    m = re.match(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", texto, re.DOTALL)
    if not m:
        return {}, texto
    import yaml

    try:
        dados = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        return {}, texto
    return (dados if isinstance(dados, dict) else {}), texto[m.end():]


def titulo_do_texto(texto: str, padrao: str) -> str:
    m = re.search(r"^#\s+(.+)$", texto, re.MULTILINE)
    return m.group(1).strip() if m else padrao


def ingerir_pasta(
    base: Base,
    raiz: Path,
    *,
    tamanho: int = 1200,
    sobreposicao: int = 200,
    remover_ausentes: bool = True,
    cofre_padrao: str = "administrativo",
    isentos: tuple[str, ...] = ("comercial",),
    contato: str = "",
) -> Relatorio:
    raiz = raiz.resolve()
    rel = Relatorio()
    vistos: set[str] = set()
    for arq in sorted(raiz.rglob("*")):
        if not arq.is_file() or arq.suffix.lower() not in EXTENSOES or arq.name.startswith((".", "~$", "_")):
            continue
        caminho = arq.relative_to(raiz).as_posix()
        vistos.add(caminho)
        pastas = list(Path(caminho).parts[:-1]) + [None, None, None]
        cofre, setor, atribuicao = pastas[:3]
        try:
            texto = ler_arquivo(arq)
            cab, corpo = separar_cabecalho(texto)
            if not corpo.strip():
                rel.erros[caminho] = "arquivo sem texto extraível (PDF escaneado?)"
                continue
            titulo = str(cab.get("titulo") or titulo_do_texto(corpo, arq.stem.replace("-", " ").replace("_", " ")))
            tags = cab.get("palavras_chave") or []
            cofre_doc = str(cab.get("cofre") or cofre or cofre_padrao)
            setor_doc = str(cab.get("setor") or setor or "") or None
            # v0.10: o cabeçalho `empresa:` liga o documento a uma empresa licenciada
            # `escopo: grupo` = regra do grupo todo (como a das empresas licenciadas): não pertence a uma empresa.
            # Só vale em arquivo da pasta de conhecimento (quem tem acesso à VPS); agentes não conseguem usar.
            if str(cab.get("escopo") or "").lower() == "grupo":
                empresa = None
            else:
                empresa = base.resolver_empresa(cab.get("empresa"), cofre=cofre_doc, setor=setor_doc,
                                                isentos=isentos, contato=contato)
            _, mudou = base.salvar_documento(
                empresa=empresa,
                caminho=caminho,
                titulo=titulo,
                conteudo=texto,
                trechos=dividir(corpo, tamanho, sobreposicao),
                cofre=str(cab.get("cofre") or cofre or cofre_padrao),
                setor=str(cab.get("setor") or setor or "") or None,
                atribuicao=str(cab.get("atribuicao") or cab.get("atribuição") or atribuicao or "") or None,
                tags=[str(t) for t in tags] if isinstance(tags, list) else [],
            )
            (rel.novos_ou_alterados if mudou else rel.sem_mudanca).append(caminho)
        except Exception as e:  # noqa: BLE001 - um arquivo ruim não derruba a ingestão
            log.exception("Falha ao ingerir %s", caminho)
            rel.erros[caminho] = str(e)
    if remover_ausentes:
        for caminho in sorted(base.caminhos("documento") - vistos):
            base.remover_documento(caminho)
            rel.removidos.append(caminho)
    return rel
