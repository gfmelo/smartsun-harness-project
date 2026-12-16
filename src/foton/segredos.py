"""Detector de segredos (v0.6): o Fóton nunca recebe nem guarda credenciais.

As credenciais ficam no cofre do OpenBot ou do GrokBot, em cada máquina. O Fóton só
declara quais são necessárias (nome, descrição, onde obter, escopo mínimo). Este módulo
recusa texto que pareça conter o VALOR de uma credencial: chaves de API, tokens, senhas,
cadeias de conexão com senha, chaves privadas.

É uma barreira heurística, não uma garantia: ela pega os formatos comuns e atribuições
do tipo `senha: valor`, mas não reconhece uma senha escrita no meio de uma frase.
"""

from __future__ import annotations

import re

_PALAVRAS = r"(?:senha|password|passwd|pwd|token|secret|segredo|api[ _-]?key|apikey|chave[ _-]?(?:de[ _-]?)?api|client[ _-]?secret|access[ _-]?key)"

# valor com cara de segredo: sem espaços, 8+ caracteres, com letra e número
_VALOR = r"(?=[^\s'\"`]*\d)(?=[^\s'\"`]*[A-Za-z])[^\s'\"`]{8,}"

PADROES: list[tuple[str, re.Pattern]] = [
    ("chave privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("chave de API (sk-, xai-, ghp_ ...)", re.compile(
        r"(?i)\b(?:sk|xai|pk|rk)[-_][A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bglpat-[A-Za-z0-9_-]{16,}"
        r"|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{30,}|\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("token do Fóton (ftag_)", re.compile(r"\bft(ag|b)_[A-Za-z0-9_-]{20,}")),
    ("token Bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{20,}")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("endereço com usuário e senha", re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]{3,}@")),
    ("senha ou token atribuído", re.compile(rf"(?i)\b{_PALAVRAS}\b[\"']?\s*(?:[:=]|é|eh|is)\s*[\"'`]?({_VALOR})")),
]


def detectar_segredo(texto: str | None) -> str | None:
    """Nome do tipo de segredo encontrado, ou None."""
    if not texto:
        return None
    for nome, padrao in PADROES:
        if padrao.search(texto):
            return nome
    return None


def exigir_sem_segredo(texto: str | None, campo: str) -> None:
    """Levanta ValueError (mensagem para a pessoa) se o texto parecer ter uma credencial."""
    achado = detectar_segredo(texto)
    if achado:
        raise ValueError(
            f"{campo}: parece conter um segredo ({achado}). O Fóton não guarda credenciais: "
            "declare em \"Credenciais necessárias\" só o nome e como obter; o valor fica no cofre do cliente"
        )
