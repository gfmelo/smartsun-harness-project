"""Servidor de autorização OAuth do Fóton (estilo Brainiac).

Fluxo (OAuth 2.1, Authorization Code + PKCE S256, clientes públicos):
  1. O cliente MCP (Claude, Open Bot, ...) abre /authorize no navegador.
  2. O Fóton guarda o pedido e redireciona para /portal/autorizar?pedido=<id>.
  3. A pessoa entra com e-mail e senha do portal e consente (Permitir/Negar).
  4. O portal chama Base.oauth_decidir(), que devolve a URL de retorno com o código.
  5. O cliente troca o código em /token por um access token curto e um refresh token.
  6. O access token vale para /mcp com o acesso da pessoa NAQUELE momento:
     lê os cofres dela e grava aprendizados só nas atribuições dela.

Clientes são cadastrados pelo admin (`foton cliente criar`). Registro dinâmico
(FOTON_OAUTH_REGISTRO): "fechado" (padrão) não aceita; "aprovacao" aceita, mas o
aplicativo fica parado até um admin aprovar no portal; "aberto" libera na hora
(só para teste). Os tokens fixos de FOTON_TOKENS seguem
aceitos como modo legado (servidor a servidor).
"""

from __future__ import annotations

import time

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.concurrency import run_in_threadpool

from . import permissoes
from .auth import agente_do_token
from .base import Base
from .base_agentes import PREFIXO_TOKEN
from .config import Config

# O SDK anuncia só client_secret_post/basic nos metadados. Nossos clientes são públicos
# (PKCE, sem segredo): anunciar "none" para que clientes que só funcionam assim (OpenBot,
# Claude Code) não desistam antes do registro/login.
import mcp.server.auth.routes as _rotas_sdk

_build_original = _rotas_sdk.build_metadata


def _build_com_none(*args, **kwargs):
    meta = _build_original(*args, **kwargs)
    metodos = ["none", "client_secret_post", "client_secret_basic"]
    meta.token_endpoint_auth_methods_supported = metodos
    if meta.revocation_endpoint:
        meta.revocation_endpoint_auth_methods_supported = metodos
    return meta


_rotas_sdk.build_metadata = _build_com_none

ESCOPO_LER = "conhecimento:ler"
ESCOPO_PROPOR = "conhecimento:propor"
ESCOPOS = [ESCOPO_LER, ESCOPO_PROPOR]


class FotonOAuth:
    """Implementa OAuthAuthorizationServerProvider do SDK do MCP sobre a Base (SQLite)."""

    def __init__(self, config: Config, base: Base):
        self.config = config
        self.base = base
        self.issuer = config.url_oauth.rstrip("/")

    # ------------------------------------------------------------- clientes
    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        c = await run_in_threadpool(self.base.oauth_cliente, client_id)
        # "aguardando" volta para que /authorize responda com o motivo (ver authorize);
        # sem aprovação não sai código, então /token não emite nada para ele.
        if not c or c["situacao"] == "desativado":
            return None
        return OAuthClientInformationFull(
            client_id=c["client_id"],
            client_name=c["nome"],
            redirect_uris=c["redirect_uris"],
            token_endpoint_auth_method="none",  # cliente público com PKCE
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            scope=" ".join(ESCOPOS),
        )

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        modo = self.config.oauth_registro
        if modo not in ("aprovacao", "aberto"):
            raise RegistrationError("invalid_client_metadata", "Registro automático desligado; peça ao admin")
        pedido_id = client_info.client_id or ""
        try:
            client_id = await run_in_threadpool(
                lambda: self.base.registrar_oauth_cliente(
                    pedido_id,
                    (client_info.client_name or pedido_id)[:80],
                    [str(u) for u in client_info.redirect_uris or []],
                    aguardar_aprovacao=modo == "aprovacao",
                )
            )
        except ValueError as e:
            raise RegistrationError("invalid_client_metadata", str(e)) from e
        if client_id != pedido_id:
            # Reaproveitou um cliente equivalente: a resposta do SDK devolve este mesmo objeto.
            client_info.client_id = client_id
            return
        await run_in_threadpool(self.base.auditar, "sistema", "cliente.registrar", client_id,
                                {"nome": client_info.client_name, "modo": modo})

    # ----------------------------------------------------------- autorização
    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        c = await run_in_threadpool(self.base.oauth_cliente, client.client_id)
        if not c or not c["ativo"]:
            # Aguardando aprovação: em vez de devolver o erro ao aplicativo (que costuma mostrar só
            # "login recusado"), o navegador vai a uma página do Fóton que explica o motivo.
            return f"{self.issuer}/portal/autorizar?aguardando=1"
        escopos = [s for s in (params.scopes or ESCOPOS) if s in ESCOPOS]
        if not escopos:
            raise AuthorizeError("invalid_scope", f"Escopos aceitos: {' '.join(ESCOPOS)}")
        pedido = await run_in_threadpool(
            self.base.oauth_criar_pedido,
            client.client_id,
            {
                "state": params.state,
                "scopes": escopos,
                "code_challenge": params.code_challenge,
                "redirect_uri": str(params.redirect_uri),
                "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly,
                "resource": params.resource,
            },
        )
        return f"{self.issuer}/portal/autorizar?pedido={pedido}"

    async def load_authorization_code(self, client: OAuthClientInformationFull, authorization_code: str):
        d = await run_in_threadpool(self.base.oauth_codigo, authorization_code, client.client_id)
        if not d:
            return None
        return AuthorizationCode(
            code=authorization_code,
            scopes=d["scopes"],
            expires_at=d["expira_em"],
            client_id=d["client_id"],
            code_challenge=d["code_challenge"],
            redirect_uri=d["redirect_uri"],
            redirect_uri_provided_explicitly=bool(d["redirect_uri_provided_explicitly"]),
            resource=d.get("resource"),
            subject=d["email"],
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        if not await run_in_threadpool(self.base.oauth_consumir_codigo, authorization_code.code):
            raise TokenError("invalid_grant", "Código já usado ou expirado")
        conexao = await run_in_threadpool(
            self.base.oauth_criar_conexao,
            client.client_id,
            authorization_code.subject,
            authorization_code.scopes,
            authorization_code.resource,
        )
        return await run_in_threadpool(self._emitir_par, conexao, authorization_code.scopes)

    def _emitir_par(self, conexao_id: int, escopos: list[str]) -> OAuthToken:
        agora = int(time.time())
        access = self.base.oauth_emitir(conexao_id, "access", agora + self.config.oauth_access_segundos)
        dias = self.config.oauth_refresh_dias
        refresh = self.base.oauth_emitir(conexao_id, "refresh", agora + dias * 86400 if dias else None)
        return OAuthToken(
            access_token=access,
            expires_in=self.config.oauth_access_segundos,
            scope=" ".join(escopos),
            refresh_token=refresh,
        )

    # --------------------------------------------------------------- refresh
    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str):
        d = await run_in_threadpool(self.base.oauth_token, refresh_token, "refresh")
        if not d or d["client_id"] != client.client_id:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=d["client_id"],
            scopes=d["escopos"],
            expires_at=d["expira_em"],
            resource=d["resource"],
            subject=d["email"],
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        d = await run_in_threadpool(self.base.oauth_token, refresh_token.token, "refresh")
        if not d:
            raise TokenError("invalid_grant", "Refresh token inválido")
        escopos = [s for s in (scopes or d["escopos"]) if s in d["escopos"]]
        if scopes and len(escopos) != len(scopes):
            raise TokenError("invalid_scope", "Escopo maior que o concedido")
        # rotação: o refresh usado deixa de valer
        await run_in_threadpool(self.base.oauth_revogar_token, refresh_token.token)
        return await run_in_threadpool(self._emitir_par, d["conexao_id"], escopos)

    # ---------------------------------------------------------------- acesso
    async def load_access_token(self, token: str) -> AccessToken | None:
        """Credenciais aceitas em /mcp. Com FOTON_MCP_ACESSO=agentes (padrão, v0.5) só entram agentes
        cadastrados no portal: o token da URL do agente (ftag_...) ou uma conexão OAuth de um
        aplicativo vinculado a um agente ativo. Conexões sem agente e tokens legados são recusados."""
        if token.startswith(PREFIXO_TOKEN):
            b = await run_in_threadpool(self.base.agente_por_token, token)
            if not b or b["situacao"] != "ativo":
                await self._recusado("URL do agente inválida, revogada ou agente não ativo", "url-do-agente")
                return None
            return AccessToken(token=token, client_id=f"agente:{b['chave']}", scopes=list(ESCOPOS),
                               subject=b["dono"], claims={"agente_id": b["id"]})
        d = await run_in_threadpool(self.base.oauth_token, token, "access")
        if d and not permissoes.tem(await run_in_threadpool(self.base.usuario, d["email"]), "conexoes"):
            # v0.9: tirar a permissão "Conexões OAuth" derruba as conexões OAuth da pessoa na hora
            await self._recusado("a pessoa não tem a permissão Conexões OAuth", d["client_id"])
            return None
        if d:
            cadastro = await run_in_threadpool(self.base.agente_por_oauth_cliente, d["client_id"])
            if cadastro is None and self.config.mcp_acesso == "agentes":
                ligados = [v for v in await run_in_threadpool(self.base.vinculos_oauth_agentes)
                           if v["client_id"] == d["client_id"] and v["agente"]]
                await self._recusado(
                    "aplicativo OAuth sem agente ATIVO vinculado (vincule em Agentes > Editar cadastro)"
                    + (": vinculado a " + ", ".join(f"{v['agente']} ({v['agente_situacao']})" for v in ligados) if ligados else ""),
                    d["client_id"])
                return None
            return AccessToken(
                token=token,
                client_id=d["client_id"],
                # Conexão de um aplicativo vinculado a agente ativo tem leitura e proposta, como a URL do agente;
                # o que ele grava continua limitado pelo "Onde grava" do cadastro e entra pendente.
                scopes=list(ESCOPOS) if cadastro else d["escopos"],
                expires_at=d["expira_em"],
                resource=d["resource"],
                subject=d["email"],
                claims={"conexao_id": d["conexao_id"], "agente_id": cadastro["id"] if cadastro else None},
            )
        motivo, cid = await run_in_threadpool(self.base.oauth_token_motivo, token, "access")
        await self._recusado(motivo, cid or "desconhecido")
        if self.config.mcp_acesso == "agentes":
            return None
        # modo legado: token fixo do FOTON_TOKENS (sem usuário; acesso definido no .env)
        agente = agente_do_token(f"Bearer {token}", self.config.tokens)
        if agente:
            return AccessToken(token=token, client_id=f"legado:{agente.nome}", scopes=list(ESCOPOS),
                               claims={"legado": agente.nome})
        return None

    async def _recusado(self, motivo: str, alvo: str) -> None:
        """Registra na auditoria por que o MCP recusou um acesso (no máx. 1 vez por minuto por motivo e alvo)."""
        import time

        agora = time.time()
        recentes = self.__dict__.setdefault("_recusas", {})
        chave = (motivo, alvo)
        if agora - recentes.get(chave, 0) < 60:
            return
        recentes[chave] = agora
        if len(recentes) > 500:
            recentes.clear()
        await run_in_threadpool(self.base.auditar, "sistema", "mcp.recusado", alvo, {"motivo": motivo})

    async def revoke_token(self, token) -> None:
        if isinstance(token, RefreshToken):
            d = await run_in_threadpool(self.base.oauth_token, token.token, "refresh")
            if d:
                await run_in_threadpool(self.base.revogar_conexao, d["conexao_id"], None, d["email"])
                return
        await run_in_threadpool(self.base.oauth_revogar_token, token.token)
