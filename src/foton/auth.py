"""Autenticação por token (Authorization: Bearer <token>) e limite de uso por agente.

SUPOSIÇÃO: cada agente recebe um token próprio, configurado em FOTON_TOKENS,
com a lista de cofres que pode acessar. Para internet, colocar atrás de
HTTPS (Caddy, ver deploy/).
"""

from __future__ import annotations

import hmac
import threading
import time

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .config import Agente

ROTAS_LIVRES = {"/saude"}


def agente_do_token(cabecalho: str | None, tokens: dict[str, Agente]) -> Agente | None:
    """Tokens fixos do FOTON_TOKENS (modo legado, servidor a servidor)."""
    if not cabecalho or not cabecalho.lower().startswith("bearer "):
        return None
    recebido = cabecalho[7:].strip()
    achado = None
    for token, agente in tokens.items():  # percorre todos: tempo constante
        if hmac.compare_digest(recebido.encode(), token.encode()):
            achado = agente
    return achado


class LimiteDeTaxa:
    """Balde de fichas por agente: até `por_minuto` requisições, recarga contínua."""

    def __init__(self, por_minuto: int):
        self.capacidade = float(max(1, por_minuto))
        self.taxa = self.capacidade / 60.0
        self._baldes: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def consumir(self, chave: str) -> float:
        """Devolve 0 se liberado, ou quantos segundos esperar."""
        agora = time.monotonic()
        with self._lock:
            fichas, antes = self._baldes.get(chave, (self.capacidade, agora))
            fichas = min(self.capacidade, fichas + (agora - antes) * self.taxa)
            if fichas >= 1:
                self._baldes[chave] = (fichas - 1, agora)
                return 0.0
            self._baldes[chave] = (fichas, agora)
            return (1 - fichas) / self.taxa


class LimitePorAgente:
    """Limite de requisições por token em /mcp. A autenticação em si (OAuth ou token
    legado) é feita pelo SDK do MCP, que responde 401 com o endereço de login."""

    def __init__(self, app: ASGIApp, por_minuto: int = 120):
        self.app = app
        self.limite = LimiteDeTaxa(por_minuto)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") != "POST" or scope.get("path") != "/mcp":
            await self.app(scope, receive, send)
            return
        cabecalhos = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        aut = cabecalhos.get("authorization", "")
        if not aut.lower().startswith("bearer "):
            await self.app(scope, receive, send)
            return
        import hashlib

        chave = hashlib.sha256(aut[7:].strip().encode()).hexdigest()[:16]
        espera = self.limite.consumir(chave)
        if espera > 0:
            resp = JSONResponse(
                {"erro": "limite de requisições por minuto atingido", "tentar_em_segundos": round(espera, 1)},
                status_code=429,
                headers={"Retry-After": str(int(espera) + 1)},
            )
            await resp(scope, receive, send)
            return
        await self.app(scope, receive, send)
