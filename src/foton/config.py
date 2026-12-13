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


@dataclass
class Config:
    # Onde fica o banco SQLite (documentos, trechos, vetores e aprendizados).
    banco: Path = Path("dados/foton.db")
    # Modelo de embeddings. "hash" é um embedder offline só para testes.
    # SUPOSIÇÃO: modelo multilingual pequeno, roda em CPU (VPS 4 vCPU / 8 GB).
    modelo_embeddings: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    # Tamanho dos trechos (em caracteres) e sobreposição entre eles.
    tamanho_trecho: int = 1200
    sobreposicao: int = 200
    # Servidor HTTP.
    host: str = "127.0.0.1"
    porta: int = 8000
    # Tokens aceitos no cabeçalho "Authorization: Bearer <token>".
    # Formato: nome:token,nome2:token2 (o nome identifica o bot nos registros).
    tokens: dict[str, str] = field(default_factory=dict)
    # Hosts aceitos no cabeçalho Host (proteção contra DNS rebinding).
    hosts_permitidos: list[str] = field(default_factory=list)
    # SUPOSIÇÃO: aprendizados gravados pelos bots entram na busca na hora,
    # marcados como "pendente". Com True, só entram depois de aprovados.
    aprendizado_exige_revisao: bool = False

    @classmethod
    def do_ambiente(cls) -> "Config":
        e = os.environ
        tokens: dict[str, str] = {}
        for par in _lista(e.get("FOTON_TOKENS")):
            nome, _, token = par.partition(":")
            if token:
                tokens[token.strip()] = nome.strip()
        return cls(
            banco=Path(e.get("FOTON_BANCO", "dados/foton.db")),
            modelo_embeddings=e.get("FOTON_MODELO_EMBEDDINGS", cls.modelo_embeddings),
            tamanho_trecho=int(e.get("FOTON_TAMANHO_TRECHO", cls.tamanho_trecho)),
            sobreposicao=int(e.get("FOTON_SOBREPOSICAO", cls.sobreposicao)),
            host=e.get("FOTON_HOST", cls.host),
            porta=int(e.get("FOTON_PORTA", cls.porta)),
            tokens=tokens,
            hosts_permitidos=_lista(e.get("FOTON_HOSTS_PERMITIDOS")),
            aprendizado_exige_revisao=_bool(e.get("FOTON_APRENDIZADO_EXIGE_REVISAO"), False),
        )
