"""Configuração lida de variáveis de ambiente (prefixo FOTON_)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _lista(valor: str | None) -> list[str]:
    return [v.strip() for v in (valor or "").split(",") if v.strip()]


def _bool(valor: str | None, padrao: bool) -> bool:
    if valor is None or valor == "":
        return padrao
    return valor.strip().lower() in {"1", "true", "sim", "yes", "on"}


@dataclass(frozen=True)
class Bot:
    nome: str
    # Cofres que o bot pode ler e gravar. None = todos.
    cofres: frozenset[str] | None = None

    def pode(self, cofre: str | None) -> bool:
        return self.cofres is None or (cofre is not None and cofre in self.cofres)


BOT_LOCAL = Bot("local")


def ler_tokens(valor: str | None) -> dict[str, Bot]:
    """FOTON_TOKENS: nome:token[:cofre1|cofre2], separados por vírgula.

    ex.: grok:abc123:administrativo,openbot:def456:administrativo|comercial,admin:xyz
    Sem lista de cofres, o bot acessa todos.
    """
    from .base import normalizar

    tokens: dict[str, Bot] = {}
    for item in _lista(valor):
        partes = item.split(":")
        if len(partes) < 2 or not partes[1].strip():
            continue
        nome, token = partes[0].strip(), partes[1].strip()
        cofres = None
        if len(partes) > 2 and partes[2].strip():
            cofres = frozenset(c for c in (normalizar(x) for x in partes[2].split("|")) if c)
        tokens[token] = Bot(nome, cofres)
    return tokens


@dataclass
class Config:
    # Onde fica o banco SQLite (documentos, trechos, vetores e aprendizados).
    banco: Path = Path("dados/foton.db")
    # Modelo de embeddings. "hash" é um embedder offline só para testes.
    # SUPOSIÇÃO: modelo multilingual pequeno, roda em CPU (VPS 4 vCPU / 8 GB).
    modelo_embeddings: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    # Cofre usado quando o documento ou o bot não informa um.
    cofre_padrao: str = "administrativo"
    # Tamanho dos trechos (em caracteres) e sobreposição entre eles.
    tamanho_trecho: int = 1200
    sobreposicao: int = 200
    # Servidor HTTP.
    host: str = "127.0.0.1"
    porta: int = 8000
    # token -> Bot (ver ler_tokens).
    tokens: dict[str, Bot] = field(default_factory=dict)
    # Hosts aceitos no cabeçalho Host (proteção contra DNS rebinding).
    hosts_permitidos: list[str] = field(default_factory=list)
    # SUPOSIÇÃO: aprendizados gravados pelos bots entram na busca na hora,
    # marcados como "pendente". Com True, só entram depois de aprovados.
    aprendizado_exige_revisao: bool = False
    # Limites por bot (proteção contra bot em loop).
    requisicoes_por_minuto: int = 120
    aprendizados_por_dia: int = 50
    # Quantos cálculos de embedding rodam ao mesmo tempo.
    embeddings_simultaneos: int = 2

    @classmethod
    def do_ambiente(cls) -> "Config":
        e = os.environ
        return cls(
            banco=Path(e.get("FOTON_BANCO", "dados/foton.db")),
            modelo_embeddings=e.get("FOTON_MODELO_EMBEDDINGS", cls.modelo_embeddings),
            cofre_padrao=e.get("FOTON_COFRE_PADRAO", cls.cofre_padrao),
            tamanho_trecho=int(e.get("FOTON_TAMANHO_TRECHO", cls.tamanho_trecho)),
            sobreposicao=int(e.get("FOTON_SOBREPOSICAO", cls.sobreposicao)),
            host=e.get("FOTON_HOST", cls.host),
            porta=int(e.get("FOTON_PORTA", cls.porta)),
            tokens=ler_tokens(e.get("FOTON_TOKENS")),
            hosts_permitidos=_lista(e.get("FOTON_HOSTS_PERMITIDOS")),
            aprendizado_exige_revisao=_bool(e.get("FOTON_APRENDIZADO_EXIGE_REVISAO"), False),
            requisicoes_por_minuto=int(e.get("FOTON_REQUISICOES_POR_MINUTO", cls.requisicoes_por_minuto)),
            aprendizados_por_dia=int(e.get("FOTON_APRENDIZADOS_POR_DIA", cls.aprendizados_por_dia)),
            embeddings_simultaneos=int(e.get("FOTON_EMBEDDINGS_SIMULTANEOS", cls.embeddings_simultaneos)),
        )
