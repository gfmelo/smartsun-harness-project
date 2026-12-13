"""Autenticação simples por token (Authorization: Bearer <token>).

SUPOSIÇÃO: cada bot recebe um token próprio, configurado em FOTON_TOKENS.
Para uso por terceiros na internet, colocar atrás de HTTPS (Caddy, ver deploy/).
"""

from __future__ import annotations

import hmac

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

ROTAS_LIVRES = {"/saude"}


def bot_do_token(cabecalho: str | None, tokens: dict[str, str]) -> str | None:
    if not cabecalho or not cabecalho.lower().startswith("bearer "):
        return None
    recebido = cabecalho[7:].strip()
    for token, nome in tokens.items():
        if hmac.compare_digest(recebido, token):
            return nome
    return None


class AutenticacaoToken:
    def __init__(self, app: ASGIApp, tokens: dict[str, str]):
        self.app = app
        self.tokens = tokens

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("path") in ROTAS_LIVRES:
            await self.app(scope, receive, send)
            return
        cabecalhos = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        if bot_do_token(cabecalhos.get("authorization"), self.tokens) is None:
            resp = JSONResponse({"erro": "token ausente ou inválido"}, status_code=401)
            await resp(scope, receive, send)
            return
        await self.app(scope, receive, send)
