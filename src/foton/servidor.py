"""Servidor MCP do Fóton.

Ferramentas expostas aos bots:
  - estrutura_conhecimento: árvore cofre > setor > atribuição
  - buscar_conhecimento  : busca híbrida (significado + palavras) na base
  - ler_documento        : texto completo de um documento
  - listar_documentos    : o que existe na base
  - gravar_aprendizado   : o bot registra algo novo que aprendeu

Aprovar/rejeitar aprendizados e ingerir documentos ficam só na linha de
comando (foton ...), fora do alcance dos bots.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import __version__
from .auth import AutenticacaoToken, bot_do_token
from .base import STATUS_APROVADO, STATUS_PENDENTE, STATUS_REJEITADO, Base, normalizar
from .config import BOT_LOCAL, Bot, Config
from .portal import criar_portal, e_rota_do_portal
from .trechos import dividir

INSTRUCOES = """\
Fóton é a base de conhecimento da SmartSun Energia: rotinas, processos,
regras e aprendizados da equipe, organizados em cofre > setor > atribuição
(ex.: administrativo > financeiro > contas-a-pagar). Use estrutura_conhecimento
para ver o que existe. Antes de executar uma rotina da empresa, use
buscar_conhecimento para encontrar como a SmartSun faz e cite o título do
documento usado. Trechos com status "pendente" foram gravados por bots e
ainda não revisados por uma pessoa: use com cautela. Quando descobrir algo
novo e útil (uma exceção, um atalho, uma correção), registre com
gravar_aprendizado.
"""


def _slug(texto: str) -> str:
    return normalizar(texto)[:60] if normalizar(texto) else "aprendizado"


def _resultado(r) -> dict[str, Any]:
    return {
        "documento_id": r.documento_id,
        "titulo": r.titulo,
        "cofre": r.cofre,
        "setor": r.setor,
        "atribuicao": r.atribuicao,
        "secao": r.secao,
        "origem": r.origem,
        "status": r.status,
        "texto": r.texto,
        "pontuacao": r.pontuacao,
    }


def criar_servidor(config: Config, base: Base) -> MCPServer:
    mcp = MCPServer(name="foton", title="Fóton", version=__version__, instructions=INSTRUCOES)

    def _bot(ctx: Context | None) -> Bot:
        try:
            headers = ctx.headers if ctx is not None else None
        except ValueError:
            headers = None
        if not headers:
            return BOT_LOCAL  # stdio: uso local, sem restrição
        bot = bot_do_token(headers.get("authorization"), config.tokens)
        if bot is None:  # o middleware já barra; isto é só defesa extra
            raise PermissionError("token inválido")
        return bot

    def _cofres(bot: Bot, cofre: str | None) -> list[str] | None:
        """Cofres em que a operação pode atuar (None = todos)."""
        if cofre:
            c = normalizar(cofre)
            if not bot.pode(c):
                raise PermissionError(f"Sem acesso ao cofre '{cofre}'")
            return [c]
        return None if bot.cofres is None else sorted(bot.cofres)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def estrutura_conhecimento(ctx: Context | None = None) -> list[dict[str, Any]]:
        """Mostra como o conhecimento está organizado: cofres > setores > atribuições,
        com o número de documentos em cada um. Só aparecem os cofres a que você tem acesso."""
        return base.estrutura(_cofres(_bot(ctx), None))

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def buscar_conhecimento(
        pergunta: str,
        cofre: str | None = None,
        setor: str | None = None,
        atribuicao: str | None = None,
        limite: int = 5,
        incluir_pendentes: bool = True,
        ctx: Context | None = None,
    ) -> list[dict[str, Any]]:
        """Busca na base de conhecimento da SmartSun os trechos mais relevantes.

        Args:
            pergunta: o que você quer saber, em linguagem natural.
            cofre: limita a um cofre (ex.: "administrativo"). Sem ele, busca em todos os seus cofres.
            setor: filtra por setor dentro do cofre (ex.: "financeiro"). Opcional.
            atribuicao: filtra por atribuição dentro do setor (ex.: "contas-a-pagar"). Opcional.
            limite: quantos trechos devolver (1 a 20).
            incluir_pendentes: inclui aprendizados de bots ainda não revisados.
        """
        cofres = _cofres(_bot(ctx), cofre)
        status = (STATUS_APROVADO, STATUS_PENDENTE) if incluir_pendentes else (STATUS_APROVADO,)
        if config.aprendizado_exige_revisao:
            status = (STATUS_APROVADO,)
        resultados = base.buscar(
            pergunta, limite=max(1, min(limite, 20)), cofres=cofres, setor=setor,
            atribuicao=atribuicao, status_aceitos=status,
        )
        return [_resultado(r) for r in resultados]

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def ler_documento(documento_id: int, ctx: Context | None = None) -> dict[str, Any]:
        """Devolve o texto completo de um documento da base (use o documento_id da busca)."""
        achado = base.obter(documento_id)
        if achado is None or not _bot(ctx).pode(achado[0].cofre) or achado[0].status == STATUS_REJEITADO:
            raise ValueError(f"Documento {documento_id} não encontrado")
        doc, conteudo = achado
        return {
            "documento_id": doc.id,
            "titulo": doc.titulo,
            "cofre": doc.cofre,
            "setor": doc.setor,
            "atribuicao": doc.atribuicao,
            "origem": doc.origem,
            "status": doc.status,
            "autor": doc.autor,
            "tags": doc.tags,
            "atualizado_em": doc.atualizado_em,
            "conteudo": conteudo,
        }

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def listar_documentos(
        cofre: str | None = None,
        setor: str | None = None,
        atribuicao: str | None = None,
        origem: str | None = None,
        ctx: Context | None = None,
    ) -> list[dict[str, Any]]:
        """Lista os documentos da base.

        Args:
            cofre, setor, atribuicao: filtros opcionais da hierarquia.
            origem: "documento" (escrito pela equipe) ou "aprendizado" (gravado por bot). Opcional.
        """
        docs = base.listar(cofres=_cofres(_bot(ctx), cofre), setor=setor, atribuicao=atribuicao, origem=origem)
        return [
            {
                "documento_id": d.id,
                "titulo": d.titulo,
                "cofre": d.cofre,
                "setor": d.setor,
                "atribuicao": d.atribuicao,
                "origem": d.origem,
                "status": d.status,
                "atualizado_em": d.atualizado_em,
            }
            for d in docs
            if d.status != STATUS_REJEITADO
        ]

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False))
    def gravar_aprendizado(
        titulo: str,
        conteudo: str,
        setor: str,
        atribuicao: str | None = None,
        cofre: str | None = None,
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
            setor: setor a que se aplica (ex.: "financeiro"). Veja estrutura_conhecimento.
            atribuicao: atribuição dentro do setor (ex.: "contas-a-pagar"). Opcional.
            cofre: cofre de destino. Padrão: "administrativo".
            tags: palavras-chave opcionais.
            fonte: de onde veio (ex.: "conversa com Fulano em 12/12", "erro no Omie"). Opcional.
        """
        bot = _bot(ctx)
        cofre_n = normalizar(cofre) or normalizar(config.cofre_padrao)
        _cofres(bot, cofre_n)
        titulo = titulo.strip()
        conteudo = conteudo.strip()
        if len(titulo) < 3 or len(conteudo) < 20:
            raise ValueError("Título (mín. 3 caracteres) e conteúdo (mín. 20) são obrigatórios")
        if len(conteudo) > 20_000:
            raise ValueError("Conteúdo muito longo (máx. 20.000 caracteres)")
        if not normalizar(setor):
            raise ValueError("Informe o setor")
        hoje = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        if bot is not BOT_LOCAL and base.aprendizados_desde(bot.nome, hoje.isoformat(timespec="seconds")) >= (
            config.aprendizados_por_dia
        ):
            raise PermissionError(f"Limite de {config.aprendizados_por_dia} aprendizados por dia atingido")

        relacionados: dict[int, str] = {}
        for r in base.buscar(f"{titulo}\n{conteudo}", limite=10, cofres=[cofre_n], setor=setor):
            relacionados.setdefault(r.documento_id, r.titulo)
            if len(relacionados) == 3:
                break
        texto = f"# {titulo}\n\n{conteudo}"
        if fonte:
            texto += f"\n\nFonte: {fonte}"
        carimbo = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        doc_id, _ = base.salvar_documento(
            caminho=f"{cofre_n}/aprendizados/{carimbo}-{_slug(titulo)}",
            titulo=titulo,
            conteudo=texto,
            trechos=dividir(texto, config.tamanho_trecho, config.sobreposicao),
            cofre=cofre_n,
            setor=setor,
            atribuicao=atribuicao,
            origem="aprendizado",
            status=STATUS_PENDENTE,
            autor=bot.nome,
            tags=tags or [],
        )
        return {
            "documento_id": doc_id,
            "status": STATUS_PENDENTE,
            "autor": bot.nome,
            "cofre": cofre_n,
            "setor": normalizar(setor),
            "atribuicao": normalizar(atribuicao),
            "relacionados": [{"documento_id": i, "titulo": t} for i, t in relacionados.items()],
        }

    @mcp.custom_route("/saude", methods=["GET"])
    async def saude(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "versao": __version__})

    return mcp


def criar_app_http(config: Config, base: Base):
    """App ASGI: MCP (Streamable HTTP em /mcp, token por bot) + portal web."""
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
    bots = AutenticacaoToken(app, config.tokens, config.requisicoes_por_minuto)
    portal = criar_portal(config, base)

    async def despachar(scope, receive, send):
        """Portal (pessoas, cookie) em /, /api/v1 e /portal; o resto (/mcp, /saude)
        segue para o MCP com token de bot. O lifespan vai sempre ao app do MCP,
        que mantém o gerenciador de sessões."""
        if scope["type"] == "http" and e_rota_do_portal(scope.get("path", "")):
            await portal(scope, receive, send)
        else:
            await bots(scope, receive, send)

    return despachar
