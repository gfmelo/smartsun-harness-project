"""Geração de embeddings.

Padrão: fastembed (ONNX, roda em CPU, sem GPU). O modelo é baixado do
Hugging Face na primeira execução e fica em cache.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol, Sequence


class Embedder(Protocol):
    nome: str
    dimensao: int

    def documentos(self, textos: Sequence[str]) -> list[list[float]]: ...
    def consulta(self, texto: str) -> list[float]: ...


class FastEmbedder:
    def __init__(self, modelo: str, offline: bool = False):
        """Usa primeiro o cache local (sem rede). Só baixa se o modelo não estiver no cache e
        `offline` for False. O download usa HF_TOKEN, se houver (evita o 429 do Hugging Face)."""
        from fastembed import TextEmbedding

        self.nome = modelo
        try:
            self._modelo = TextEmbedding(modelo, local_files_only=True)
        except Exception as e:  # noqa: BLE001 - fastembed levanta tipos variados quando falta o cache
            if offline:
                raise RuntimeError(
                    f"Modelo '{modelo}' não está no cache e FOTON_MODELO_OFFLINE=true. Copie a pasta "
                    "dados/cache/fastembed de outra máquina (ver docs/DEPLOY.md) ou desligue o modo offline."
                ) from e
            self._modelo = TextEmbedding(modelo)
        self.dimensao = len(self.consulta("teste"))

    def documentos(self, textos: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self._modelo.embed(list(textos))]

    def consulta(self, texto: str) -> list[float]:
        return next(iter(self._modelo.query_embed(texto))).tolist()


class HashEmbedder:
    """Embedder determinístico sem rede, só para testes e desenvolvimento.

    Não entende significado: aproxima textos que compartilham palavras.
    """

    def __init__(self, dimensao: int = 256):
        self.nome = "hash"
        self.dimensao = dimensao

    def _vetor(self, texto: str) -> list[float]:
        v = [0.0] * self.dimensao
        for palavra in re.findall(r"\w+", texto.lower()):
            h = int(hashlib.md5(palavra.encode()).hexdigest(), 16)
            v[h % self.dimensao] += 1.0 if (h >> 64) & 1 else -1.0
        norma = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norma for x in v]

    def documentos(self, textos: Sequence[str]) -> list[list[float]]:
        return [self._vetor(t) for t in textos]

    def consulta(self, texto: str) -> list[float]:
        return self._vetor(texto)


def criar_embedder(modelo: str, offline: bool = False) -> Embedder:
    if modelo == "hash":
        return HashEmbedder()
    return FastEmbedder(modelo, offline=offline)
