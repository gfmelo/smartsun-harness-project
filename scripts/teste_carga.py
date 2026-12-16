"""Teste de carga: N agentes simultâneos buscando e gravando no Fóton.

Uso (na VPS, com o servidor no ar):
    python scripts/teste_carga.py --url http://127.0.0.1:8000/mcp --token t1,t2,...,t15 --agentes 15 --chamadas 20

O limite de requisições é por agente: passe um token por agente simulado, senão
o próprio limite barra o teste (o que também é um teste útil).

Cada agente faz 4 buscas para cada aprendizado gravado. Os aprendizados de
teste ficam com título "[carga]"; rejeite-os depois com `foton rejeitar`.
Use --sem-gravar para não gravar nada na base.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import time

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

PERGUNTAS = [
    "como fazer a conciliação bancária do Bradesco",
    "quem aprova pagamento de boletos",
    "quando fecha a folha de pagamento",
    "como lançar tarifa bancária no Omie",
]


async def agente(i: int, a: argparse.Namespace, lat: list[float], erros: list[str]) -> None:
    tokens = a.token.split(",")
    token = tokens[i % len(tokens)]
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=60) as hc:
        async with streamable_http_client(a.url, http_client=hc) as (r, w, *_):
            async with ClientSession(r, w) as s:
                await s.initialize()
                for j in range(a.chamadas):
                    t = time.perf_counter()
                    try:
                        if j % 5 == 4 and not a.sem_gravar:
                            res = await s.call_tool("gravar_aprendizado", {
                                "titulo": f"[carga] agente {i} chamada {j}",
                                "conteudo": "Aprendizado gerado pelo teste de carga; pode ser rejeitado.",
                                "setor": "financeiro",
                            })
                        else:
                            res = await s.call_tool("buscar_conhecimento", {"pergunta": PERGUNTAS[j % len(PERGUNTAS)]})
                        if res.is_error:
                            erros.append(str(res.content[0].text if res.content else "erro"))
                    except Exception as e:  # noqa: BLE001
                        erros.append(repr(e))
                    lat.append(time.perf_counter() - t)


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    p.add_argument("--token", required=True, help="um token, ou vários separados por vírgula (um por agente)")
    p.add_argument("--agentes", type=int, default=15)
    p.add_argument("--chamadas", type=int, default=20)
    p.add_argument("--sem-gravar", action="store_true")
    a = p.parse_args()
    lat: list[float] = []
    erros: list[str] = []
    t0 = time.perf_counter()
    await asyncio.gather(*(agente(i, a, lat, erros) for i in range(a.agentes)))
    total = time.perf_counter() - t0
    lat.sort()
    print(f"agentes={a.agentes} chamadas={len(lat)} erros={len(erros)} tempo_total={total:.1f}s "
          f"p50={statistics.median(lat) * 1000:.0f}ms p95={lat[int(len(lat) * 0.95)] * 1000:.0f}ms "
          f"max={lat[-1] * 1000:.0f}ms")
    for e in sorted(set(erros))[:5]:
        print("  erro:", e[:200])


if __name__ == "__main__":
    asyncio.run(main())
