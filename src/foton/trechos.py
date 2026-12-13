"""Divisão de texto em trechos (chunks) para indexação.

Estratégia: separa por títulos Markdown (#, ##, ...) para que cada trecho
saiba em qual seção da rotina está; seções longas são quebradas por
parágrafo, com sobreposição.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TITULO = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


@dataclass
class Trecho:
    texto: str
    secao: str  # caminho de títulos, ex.: "Conciliação > Exceções"


def _secoes(texto: str) -> list[tuple[str, str]]:
    pilha: list[str] = []
    atual: list[str] = []
    saida: list[tuple[str, str]] = []

    def fechar() -> None:
        corpo = "\n".join(atual).strip()
        if corpo:
            saida.append((" > ".join(pilha), corpo))
        atual.clear()

    for linha in texto.splitlines():
        m = _TITULO.match(linha)
        if m:
            fechar()
            nivel = len(m.group(1))
            del pilha[nivel - 1 :]
            pilha.append(m.group(2))
        else:
            atual.append(linha)
    fechar()
    return saida


def dividir(texto: str, tamanho: int = 1200, sobreposicao: int = 200) -> list[Trecho]:
    trechos: list[Trecho] = []
    for secao, corpo in _secoes(texto):
        paragrafos = [p.strip() for p in re.split(r"\n\s*\n", corpo) if p.strip()]
        buffer = ""
        for p in paragrafos:
            while len(p) > tamanho:  # parágrafo gigante: corta no tamanho
                if buffer:
                    trechos.append(Trecho(buffer, secao))
                    buffer = ""
                trechos.append(Trecho(p[:tamanho], secao))
                p = p[tamanho - sobreposicao :]
            if buffer and len(buffer) + len(p) + 2 > tamanho:
                trechos.append(Trecho(buffer, secao))
                buffer = buffer[-sobreposicao:].lstrip() if sobreposicao else ""
                buffer = f"{buffer}\n\n{p}" if buffer else p
            else:
                buffer = f"{buffer}\n\n{p}" if buffer else p
        if buffer:
            trechos.append(Trecho(buffer, secao))
    return trechos
