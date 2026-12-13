"""Servidor MCP do Fóton.

Ferramentas expostas aos bots:
  - identidade            : quem é o bot, de quem é o token e o escopo dele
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
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions

from .auth import LimitePorBot, bot_do_token
from .base import STATUS_APROVADO, STATUS_PENDENTE, STATUS_REJEITADO, Base, normalizar
from .config import BOT_LOCAL, Bot, Config
from .portal import criar_portal, e_rota_do_portal
from .oauth import ESCOPO_LER, ESCOPO_PROPOR, ESCOPOS, FotonOAuth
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


def _token_da_requisicao(ctx: Context | None) -> AccessToken | None:
    """Access token validado pelo SDK para esta requisição (None em stdio/testes)."""
    try:
        req = ctx.request_context.request if ctx is not None else None
    except (ValueError, AttributeError):
        req = None
    usuario = getattr(req, "scope", {}).get("user") if req is not None else None
    if isinstance(usuario, AuthenticatedUser):
        return usuario.access_token
    return get_access_token()


def criar_servidor(config: Config, base: Base, *, oauth: bool = False) -> MCPServer:
    kw: dict[str, Any] = {}
    if oauth:
        url = config.url_oauth
        kw["auth_server_provider"] = FotonOAuth(config, base)
        kw["auth"] = AuthSettings(
            issuer_url=url,
            resource_server_url=f"{url}/mcp",
            service_documentation_url=f"{url}/",
            required_scopes=[ESCOPO_LER],
            client_registration_options=ClientRegistrationOptions(
                enabled=config.oauth_registro_aberto, valid_scopes=ESCOPOS, default_scopes=ESCOPOS
            ),
            revocation_options=RevocationOptions(enabled=True),
            validate_token_resource=False,
        )
    mcp = MCPServer(name="foton", title="Fóton", version=__version__, instructions=INSTRUCOES, **kw)

    def _bot(ctx: Context | None) -> Bot:
        tok = _token_da_requisicao(ctx)
        if tok is None:
            try:
                headers = ctx.headers if ctx is not None else None
            except ValueError:
                headers = None
            if headers and headers.get("authorization"):  # sem OAuth configurado: token legado
                bot = bot_do_token(headers.get("authorization"), config.tokens)
                if bot is None:
                    raise PermissionError("token inválido")
                return bot
            return BOT_LOCAL  # stdio: uso local, sem restrição
        claims = tok.claims or {}
        if "legado" in claims:
            bot = next((b for b in config.tokens.values() if b.nome == claims["legado"]), None)
            if bot is None:
                raise PermissionError("token inválido")
            return bot
        u = base.usuario(tok.subject or "")
        if not u or not u["ativo"]:
            raise PermissionError("usuário desativado")
        cliente = base.oauth_cliente(tok.client_id)
        nome = f"{cliente['nome'] if cliente else tok.client_id} ({u['email']})"
        return Bot.do_acesso(nome, u["acesso"], dono=u["email"], token_id=claims.get("conexao_id"),
                             escopos=frozenset(tok.scopes))

    def _cofres(bot: Bot, cofre: str | None) -> list[str] | None:
        """Cofres em que a operação pode atuar (None = todos)."""
        if cofre:
            c = normalizar(cofre)
            if not bot.pode(c):
                raise PermissionError(f"Sem acesso ao cofre '{cofre}'")
            return [c]
        return None if bot.cofres is None else sorted(bot.cofres)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def identidade(ctx: Context | None = None) -> dict[str, Any]:
        """Quem é você para o Fóton: nome do bot, usuário dono do token, cofres que pode ler
        e onde pode gravar aprendizados. Chame no início para saber o seu escopo."""
        bot = _bot(ctx)
        return {
            "bot": bot.nome,
            "dono": bot.dono,
            "cofres_leitura": "todos" if bot.cofres is None else sorted(bot.cofres),
            "gravacao": bot.escopo_texto(),
            "escopos": "todos" if bot.escopos is None else sorted(bot.escopos),
        }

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
        if bot.escopos is not None and ESCOPO_PROPOR not in bot.escopos:
            raise PermissionError("Esta conexão não tem o escopo conhecimento:propor")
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
        if not bot.pode_gravar(cofre_n, normalizar(setor), normalizar(atribuicao)):
            raise PermissionError(
                "Você só pode gravar aprendizados em: " + ", ".join(bot.escopo_texto())
                + ". Informe setor e atribuição dentro desse escopo (veja a ferramenta identidade)."
            )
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

    @mcp.custom_route("/health", methods=["GET"])  # nome usado por monitores e clientes MCP
    async def health(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "versao": __version__})

    return mcp


def criar_app_http(config: Config, base: Base):
    """App ASGI: MCP (Streamable HTTP em /mcp, OAuth ou token legado) + portal web.

    Rotas: /mcp (bots), /authorize /token /revoke /.well-known/* (OAuth, servidas pelo SDK),
    /, /portal/*, /api/v1/* (pessoas, cookie), /saude (livre)."""
    mcp = criar_servidor(config, base, oauth=True)
    seguranca = None
    if config.hosts_permitidos:
        seguranca = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=config.hosts_permitidos,
            allowed_origins=[f"https://{h}" for h in config.hosts_permitidos],
        )
    app = mcp.streamable_http_app(host=config.host, transport_security=seguranca)
    bots = LimitePorBot(app, config.requisicoes_por_minuto)
    portal = criar_portal(config, base)

    async def despachar(scope, receive, send):
        """Portal (pessoas, cookie) em /, /api/v1 e /portal; o resto (/mcp, OAuth, /saude)
        segue para o app do MCP. O lifespan vai sempre ao app do MCP, que mantém o
        gerenciador de sessões."""
        if scope["type"] == "http" and e_rota_do_portal(scope.get("path", "")):
            await portal(scope, receive, send)
        else:
            await bots(scope, receive, send)

    return despachar
