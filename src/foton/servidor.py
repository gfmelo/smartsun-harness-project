"""Servidor MCP do Fóton.

Ferramentas expostas aos bots:
  - buscar_conhecimento  : busca híbrida (significado + palavras) na base
  - ler_documento        : texto completo de um documento
  - listar_documentos    : o que existe na base
  - gravar_aprendizado   : o bot registra algo novo que aprendeu

Aprovar/rejeitar aprendizados e ingerir documentos ficam só na linha de
comando (foton ...), fora do alcance dos bots.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import __version__
from .auth import AutenticacaoToken, bot_do_token
from .base import STATUS_APROVADO, STATUS_PENDENTE, Base
from .config import Config
from .trechos import dividir

INSTRUCOES = """\
Fóton é a base de conhecimento da SmartSun Energia: rotinas, processos,
regras e aprendizados da equipe. Antes de executar uma rotina da empresa,
use buscar_conhecimento para encontrar como a SmartSun faz. Cite o título
do documento usado. Trechos com status "pendente" foram gravados por bots
e ainda não revisados por uma pessoa: use com cautela. Quando descobrir algo
novo e útil (uma exceção, um atalho, uma correção), registre com
gravar_aprendizado.
"""


def _slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:60] or "aprendizado"


def criar_servidor(config: Config, base: Base) -> MCPServer:
    mcp = MCPServer(name="foton", title="Fóton", version=__version__, instructions=INSTRUCOES)

    def _bot(ctx: Context | None) -> str:
        try:
            headers = ctx.headers if ctx is not None else None
        except ValueError:
            headers = None
        if not headers:
            return "local"
        return bot_do_token(headers.get("authorization"), config.tokens) or "desconhecido"

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def buscar_conhecimento(
        pergunta: str, setor: str | None = None, limite: int = 5, incluir_pendentes: bool = True
    ) -> list[dict[str, Any]]:
        """Busca na base de conhecimento da SmartSun os trechos mais relevantes.

        Args:
            pergunta: o que você quer saber, em linguagem natural.
            setor: filtra por setor (ex.: "administrativo"). Opcional.
            limite: quantos trechos devolver (1 a 20).
            incluir_pendentes: inclui aprendizados de bots ainda não revisados.
        """
        status = (STATUS_APROVADO, STATUS_PENDENTE) if incluir_pendentes else (STATUS_APROVADO,)
        if config.aprendizado_exige_revisao:
            status = (STATUS_APROVADO,)
        resultados = base.buscar(pergunta, limite=max(1, min(limite, 20)), setor=setor, status_aceitos=status)
        return [
            {
                "documento_id": r.documento_id,
                "titulo": r.titulo,
                "secao": r.secao,
                "setor": r.setor,
                "origem": r.origem,
                "status": r.status,
                "texto": r.texto,
                "pontuacao": r.pontuacao,
            }
            for r in resultados
        ]

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def ler_documento(documento_id: int) -> dict[str, Any]:
        """Devolve o texto completo de um documento da base (use o documento_id da busca)."""
        achado = base.obter(documento_id)
        if achado is None:
            raise ValueError(f"Documento {documento_id} não encontrado")
        doc, conteudo = achado
        return {
            "documento_id": doc.id,
            "titulo": doc.titulo,
            "setor": doc.setor,
            "origem": doc.origem,
            "status": doc.status,
            "autor": doc.autor,
            "atualizado_em": doc.atualizado_em,
            "conteudo": conteudo,
        }

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def listar_documentos(setor: str | None = None, origem: str | None = None) -> list[dict[str, Any]]:
        """Lista os documentos da base.

        Args:
            setor: filtra por setor. Opcional.
            origem: "documento" (escrito pela equipe) ou "aprendizado" (gravado por bot). Opcional.
        """
        return [
            {
                "documento_id": d.id,
                "titulo": d.titulo,
                "setor": d.setor,
                "origem": d.origem,
                "status": d.status,
                "atualizado_em": d.atualizado_em,
            }
            for d in base.listar(setor=setor, origem=origem)
            if d.status != "rejeitado"
        ]

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False))
    def gravar_aprendizado(
        titulo: str,
        conteudo: str,
        setor: str = "administrativo",
        tags: list[str] | None = None,
        fonte: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        """Registra na base um aprendizado novo (exceção, correção, atalho, regra descoberta).

        Escreva de forma que outra pessoa ou bot entenda sem contexto: o que,
        quando se aplica e por quê. O aprendizado entra como "pendente" até
        uma pessoa revisar.

        Args:
            titulo: resumo curto do aprendizado.
            conteudo: o aprendizado em si, em texto (Markdown é bem-vindo).
            setor: setor a que se aplica.
            tags: palavras-chave opcionais.
            fonte: de onde veio (ex.: "conversa com Fulano em 12/12", "erro no Omie"). Opcional.
        """
        titulo = titulo.strip()
        conteudo = conteudo.strip()
        if len(titulo) < 3 or len(conteudo) < 20:
            raise ValueError("Título (mín. 3 caracteres) e conteúdo (mín. 20) são obrigatórios")
        if len(conteudo) > 20_000:
            raise ValueError("Conteúdo muito longo (máx. 20.000 caracteres)")
        bot = _bot(ctx)
        relacionados: dict[int, str] = {}
        for r in base.buscar(f"{titulo}\n{conteudo}", limite=10, setor=setor):
            relacionados.setdefault(r.documento_id, r.titulo)
            if len(relacionados) == 3:
                break
        texto = f"# {titulo}\n\n{conteudo}"
        if fonte:
            texto += f"\n\nFonte: {fonte}"
        carimbo = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        doc_id, _ = base.salvar_documento(
            caminho=f"aprendizados/{carimbo}-{_slug(titulo)}",
            titulo=titulo,
            conteudo=texto,
            trechos=dividir(texto, config.tamanho_trecho, config.sobreposicao),
            setor=setor,
            origem="aprendizado",
            status=STATUS_PENDENTE,
            autor=bot,
            tags=tags or [],
        )
        return {
            "documento_id": doc_id,
            "status": STATUS_PENDENTE,
            "autor": bot,
            "relacionados": [{"documento_id": i, "titulo": t} for i, t in relacionados.items()],
        }

    @mcp.custom_route("/saude", methods=["GET"])
    async def saude(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "versao": __version__})

    return mcp


def criar_app_http(config: Config, base: Base):
    """App ASGI (Streamable HTTP em /mcp) com autenticação por token."""
    if not config.tokens:
        raise RuntimeError("Defina FOTON_TOKENS (ex.: grok:um-token-longo) antes de abrir o servidor HTTP")
    mcp = criar_servidor(config, base)
    seguranca = None
    if config.hosts_permitidos:
        seguranca = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=config.hosts_permitidos,
            allowed_origins=[f"https://{h}" for h in config.hosts_permitidos],
        )
    app = mcp.streamable_http_app(host=config.host, transport_security=seguranca)
    return AutenticacaoToken(app, config.tokens)
