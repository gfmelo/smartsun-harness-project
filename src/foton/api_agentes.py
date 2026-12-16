"""URL do agente (v0.5): o endereço que a pessoa copia do portal e entrega ao OpenBot ou GrokBot.

    GET  /a/<token>            manifesto (ETag; If-None-Match -> 304 quando nada mudou)
    GET  /a/<token>/pacote     arquivos prontos para o cliente (?cliente=openbot|grokbot|outro|neutro)
    POST /a/<token>/estado     o agente informa o hash aplicado e se deu certo (ok | erro | modificado)
    GET  /a/<token>/propostas  situação das propostas do agente
    POST /a/<token>/propostas  proposta de melhoria da própria definição
         /a/<token>/mcp        MCP (Streamable HTTP) com o token da URL como credencial

O token tem 256 bits, o banco guarda só o sha256, e a pessoa ou o admin troca ou revoga
a URL no portal. O token vai no caminho: o log de acesso do uvicorn esconde esse trecho
(ver cli.py) e o Caddy não grava log de acesso.
"""

from __future__ import annotations

import re
from typing import Any

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from . import catalogo
from .auth import LimiteDeTaxa
from .base import Base
from .config import Config

_TOKEN = re.compile(r"^/a/(ftag_[A-Za-z0-9_-]{20,90})/mcp/?$")
_ESCONDER = re.compile(r"/(a/ftag|b/ftb)_[A-Za-z0-9_-]+")


def esconder_token(texto: str) -> str:
    """Para logs: /a/ftag_xxx... vira /a/ftag_***."""
    return _ESCONDER.sub(lambda m: m.group(0)[:m.group(0).index("_") + 1] + "***", texto)


def reescrever_mcp_do_agente(scope) -> dict | None:
    """/a/<token>/mcp vira /mcp com 'Authorization: Bearer <token>', para o MCP do SDK
    autenticar o agente pelo mesmo caminho dos outros tokens. None se não for o MCP do agente."""
    m = _TOKEN.match(scope.get("path", ""))
    if not m:
        return None
    token = m.group(1)
    headers = [(k, v) for k, v in scope.get("headers", []) if k.lower() != b"authorization"]
    headers.append((b"authorization", f"Bearer {token}".encode()))
    return {**scope, "path": "/mcp", "raw_path": b"/mcp", "headers": headers}


def criar_api_agentes(config: Config, base: Base) -> Starlette:
    limite = LimiteDeTaxa(config.requisicoes_por_minuto)

    def _json(dados: Any, status: int = 200, **headers) -> JSONResponse:
        return JSONResponse(dados, status_code=status, headers={"Cache-Control": "no-store", **headers})

    def _url(req: Request, token: str) -> str:
        raiz = config.url_publica.rstrip("/") if config.url_publica else f"{req.url.scheme}://{req.url.netloc}"
        return f"{raiz}/a/{token}"

    async def _carregar(req: Request):
        """(token, cadastro, leitor) ou uma resposta de erro."""
        ip = req.client.host if req.client else "?"
        espera = limite.consumir(f"ip:{ip}")
        if espera > 0:
            return None, _json({"erro": "muitas requisições", "tentar_em_segundos": round(espera, 1)}, 429,
                               **{"Retry-After": str(int(espera) + 1)})
        token = req.path_params["token"]
        cadastro = await run_in_threadpool(base.agente_por_token, token)
        if not cadastro:
            return None, _json({"erro": "URL de agente inválida ou revogada. Peça uma URL nova no portal do Fóton."}, 404)
        leitor = await run_in_threadpool(catalogo.agente_do_cadastro, base, cadastro)
        if leitor is None:
            return None, _json({"erro": f"agente {cadastro['situacao']}; fale com o administrador do Fóton"}, 403)
        return (token, cadastro, leitor), None

    async def _corpo(req: Request) -> dict | None:
        if not req.headers.get("content-type", "").startswith("application/json"):
            return None
        try:
            d = await req.json()
        except ValueError:
            return None
        return d if isinstance(d, dict) else None

    async def manifesto(req: Request):
        ctx, erro = await _carregar(req)
        if erro:
            return erro
        token, cadastro, leitor = ctx
        m = await run_in_threadpool(catalogo.montar_manifesto, base, cadastro, leitor, _url(req, token))
        await run_in_threadpool(base.registrar_estado_agente, cadastro["id"])
        etag = f'"{m["hash"]}"'
        if req.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "no-store"})
        return _json(m, ETag=etag)

    async def pacote(req: Request):
        ctx, erro = await _carregar(req)
        if erro:
            return erro
        token, cadastro, leitor = ctx
        cliente = req.query_params.get("cliente") or cadastro["cliente"]
        m = await run_in_threadpool(catalogo.montar_manifesto, base, cadastro, leitor, _url(req, token))
        try:
            return _json(catalogo.renderizar(m, cliente), ETag=f'"{m["hash"]}"')
        except ValueError as e:
            return _json({"erro": str(e)}, 400)

    async def estado(req: Request):
        ctx, erro = await _carregar(req)
        if erro:
            return erro
        _, cadastro, _ = ctx
        d = await _corpo(req)
        if d is None:
            return _json({"erro": "envie JSON"}, 415)
        situacao = d.get("situacao")
        if situacao not in ("ok", "erro", "modificado"):
            return _json({"erro": "situacao: ok, erro ou modificado"}, 400)
        h = str(d.get("hash") or "")[:80] or None
        msg = str(d.get("mensagem") or "")[:500]
        anterior = cadastro.get("ultima_situacao")
        await run_in_threadpool(lambda: base.registrar_estado_agente(cadastro["id"], hash_=h, situacao=situacao, mensagem=msg))
        if situacao != "ok" and situacao != anterior:
            await run_in_threadpool(base.auditar, f"agente:{cadastro['chave']}", f"agente.estado.{situacao}",
                                    f"agente:{cadastro['chave']}", {"hash": h, "mensagem": msg})
        return _json({"ok": True})

    async def propostas(req: Request):
        ctx, erro = await _carregar(req)
        if erro:
            return erro
        _, cadastro, _ = ctx
        if req.method == "GET":
            lista = await run_in_threadpool(lambda: base.propostas_agente(agente_id=cadastro["id"], limite=50))
            return _json([{k: p[k] for k in ("id", "titulo", "situacao", "motivo", "versao_criada", "criado_em",
                                             "decidido_em")} for p in lista])
        d = await _corpo(req)
        if d is None:
            return _json({"erro": "envie JSON"}, 415)
        try:
            r = await run_in_threadpool(lambda: catalogo.registrar_proposta(
                base, cadastro, titulo=d.get("titulo"), descricao=d.get("descricao"), definicao=d.get("definicao"),
                autor=f"agente:{cadastro['chave']}", origem="agente"))
        except PermissionError as e:
            return _json({"erro": str(e)}, 429)
        except ValueError as e:
            return _json({"erro": str(e)}, 400)
        return _json(r, 201)

    return Starlette(routes=[
        Route("/a/{token}", manifesto, methods=["GET"]),
        Route("/a/{token}/pacote", pacote, methods=["GET"]),
        Route("/a/{token}/estado", estado, methods=["POST"]),
        Route("/a/{token}/propostas", propostas, methods=["GET", "POST"]),
    ])
