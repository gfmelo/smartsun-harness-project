"""Leitura de arquivos para texto puro."""

from __future__ import annotations

from pathlib import Path

EXTENSOES = {".md", ".markdown", ".txt", ".pdf", ".docx"}


def ler_arquivo(caminho: Path) -> str:
    ext = caminho.suffix.lower()
    if ext in {".md", ".markdown", ".txt"}:
        return caminho.read_text(encoding="utf-8", errors="replace")
    if ext == ".pdf":
        from pypdf import PdfReader

        paginas = [p.extract_text() or "" for p in PdfReader(str(caminho)).pages]
        return "\n\n".join(paginas)
    if ext == ".docx":
        import docx

        d = docx.Document(str(caminho))
        partes: list[str] = []
        for p in d.paragraphs:
            texto = p.text.strip()
            if not texto:
                continue
            estilo = (p.style.name or "").lower() if p.style is not None else ""
            if estilo.startswith("heading") or estilo.startswith("título"):
                nivel = "".join(c for c in estilo if c.isdigit()) or "1"
                texto = "#" * int(nivel) + " " + texto
            partes.append(texto)
        for tabela in d.tables:
            for linha in tabela.rows:
                partes.append(" | ".join(c.text.strip() for c in linha.cells))
        return "\n\n".join(partes)
    raise ValueError(f"Formato não suportado: {ext}")
