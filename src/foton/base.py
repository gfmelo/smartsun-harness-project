"""Base de conhecimento: SQLite + sqlite-vec (vetores) + FTS5 (palavras).

Tudo fica em um único arquivo .db, fácil de copiar para backup.
A busca é híbrida: une o resultado por significado (vetores) com o
resultado por palavras (FTS5) usando Reciprocal Rank Fusion.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import sqlite_vec

from .embeddings import Embedder
from .trechos import Trecho

STATUS_APROVADO = "aprovado"
STATUS_PENDENTE = "pendente"
STATUS_REJEITADO = "rejeitado"


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


@dataclass
class Resultado:
    trecho_id: int
    documento_id: int
    titulo: str
    caminho: str
    setor: str | None
    origem: str
    status: str
    secao: str
    texto: str
    pontuacao: float


@dataclass
class Documento:
    id: int
    caminho: str
    titulo: str
    setor: str | None
    origem: str
    status: str
    autor: str | None
    tags: list[str] = field(default_factory=list)
    criado_em: str = ""
    atualizado_em: str = ""
    trechos: int = 0


class Base:
    def __init__(self, caminho: Path | str, embedder: Embedder):
        self.embedder = embedder
        if str(caminho) != ":memory:":
            Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(caminho), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.enable_load_extension(True)
        sqlite_vec.load(self._db)
        self._db.enable_load_extension(False)
        self._lock = threading.RLock()
        self._criar_esquema()

    # ------------------------------------------------------------------ esquema
    def _criar_esquema(self) -> None:
        db = self._db
        with self._lock, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT);
                CREATE TABLE IF NOT EXISTS documentos (
                    id INTEGER PRIMARY KEY,
                    caminho TEXT NOT NULL UNIQUE,
                    titulo TEXT NOT NULL,
                    setor TEXT,
                    origem TEXT NOT NULL DEFAULT 'documento',  -- documento | aprendizado
                    status TEXT NOT NULL DEFAULT 'aprovado',   -- aprovado | pendente | rejeitado
                    autor TEXT,
                    tags TEXT NOT NULL DEFAULT '[]',
                    hash TEXT NOT NULL,
                    conteudo TEXT NOT NULL,
                    criado_em TEXT NOT NULL,
                    atualizado_em TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS trechos (
                    id INTEGER PRIMARY KEY,
                    documento_id INTEGER NOT NULL REFERENCES documentos(id) ON DELETE CASCADE,
                    ordem INTEGER NOT NULL,
                    secao TEXT NOT NULL DEFAULT '',
                    texto TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS trechos_doc ON trechos(documento_id);
                CREATE VIRTUAL TABLE IF NOT EXISTS trechos_fts USING fts5(
                    texto, secao, tokenize='unicode61 remove_diacritics 2'
                );
                """
            )
            modelo = self._meta("modelo")
            if modelo is None:
                db.execute(
                    f"CREATE VIRTUAL TABLE IF NOT EXISTS trechos_vec USING vec0("
                    f"embedding float[{self.embedder.dimensao}] distance_metric=cosine)"
                )
                self._set_meta("modelo", self.embedder.nome)
                self._set_meta("dimensao", str(self.embedder.dimensao))
            elif modelo != self.embedder.nome:
                raise RuntimeError(
                    f"O banco foi indexado com o modelo '{modelo}', mas a configuração usa "
                    f"'{self.embedder.nome}'. Use o mesmo modelo ou rode 'foton reindexar'."
                )

    def _meta(self, chave: str) -> str | None:
        row = self._db.execute("SELECT valor FROM meta WHERE chave=?", (chave,)).fetchone()
        return row[0] if row else None

    def _set_meta(self, chave: str, valor: str) -> None:
        self._db.execute(
            "INSERT INTO meta(chave, valor) VALUES(?, ?) "
            "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
            (chave, valor),
        )

    # ------------------------------------------------------------------ escrita
    def salvar_documento(
        self,
        *,
        caminho: str,
        titulo: str,
        conteudo: str,
        trechos: list[Trecho],
        setor: str | None = None,
        origem: str = "documento",
        status: str = STATUS_APROVADO,
        autor: str | None = None,
        tags: list[str] | None = None,
    ) -> tuple[int, bool]:
        """Insere ou atualiza um documento. Devolve (id, mudou)."""
        h = hash_texto(conteudo)
        vetores = self.embedder.documentos([f"{t.secao}\n{t.texto}" for t in trechos]) if trechos else []
        agora = _agora()
        with self._lock, self._db as db:
            atual = db.execute("SELECT id, hash FROM documentos WHERE caminho=?", (caminho,)).fetchone()
            if atual and atual["hash"] == h:
                return atual["id"], False
            if atual:
                doc_id = atual["id"]
                self._apagar_trechos(doc_id)
                db.execute(
                    "UPDATE documentos SET titulo=?, setor=?, origem=?, status=?, autor=?, tags=?, "
                    "hash=?, conteudo=?, atualizado_em=? WHERE id=?",
                    (titulo, setor, origem, status, autor, json.dumps(tags or []), h, conteudo, agora, doc_id),
                )
            else:
                cur = db.execute(
                    "INSERT INTO documentos(caminho, titulo, setor, origem, status, autor, tags, hash, "
                    "conteudo, criado_em, atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (caminho, titulo, setor, origem, status, autor, json.dumps(tags or []), h, conteudo, agora, agora),
                )
                doc_id = cur.lastrowid
            for ordem, (t, v) in enumerate(zip(trechos, vetores)):
                cur = db.execute(
                    "INSERT INTO trechos(documento_id, ordem, secao, texto) VALUES (?,?,?,?)",
                    (doc_id, ordem, t.secao, t.texto),
                )
                tid = cur.lastrowid
                db.execute("INSERT INTO trechos_fts(rowid, texto, secao) VALUES (?,?,?)", (tid, t.texto, t.secao))
                db.execute(
                    "INSERT INTO trechos_vec(rowid, embedding) VALUES (?, ?)",
                    (tid, sqlite_vec.serialize_float32(v)),
                )
            return doc_id, True

    def _apagar_trechos(self, doc_id: int) -> None:
        ids = [r[0] for r in self._db.execute("SELECT id FROM trechos WHERE documento_id=?", (doc_id,))]
        for tid in ids:
            self._db.execute("DELETE FROM trechos_fts WHERE rowid=?", (tid,))
            self._db.execute("DELETE FROM trechos_vec WHERE rowid=?", (tid,))
        self._db.execute("DELETE FROM trechos WHERE documento_id=?", (doc_id,))

    def remover_documento(self, caminho: str) -> bool:
        with self._lock, self._db as db:
            row = db.execute("SELECT id FROM documentos WHERE caminho=?", (caminho,)).fetchone()
            if not row:
                return False
            self._apagar_trechos(row["id"])
            db.execute("DELETE FROM documentos WHERE id=?", (row["id"],))
            return True

    def definir_status(self, doc_id: int, status: str) -> bool:
        with self._lock, self._db as db:
            cur = db.execute(
                "UPDATE documentos SET status=?, atualizado_em=? WHERE id=?", (status, _agora(), doc_id)
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------ leitura
    def buscar(
        self,
        consulta: str,
        *,
        limite: int = 5,
        setor: str | None = None,
        status_aceitos: tuple[str, ...] = (STATUS_APROVADO, STATUS_PENDENTE),
        origem: str | None = None,
    ) -> list[Resultado]:
        candidatos = max(limite * 5, 20)
        rrf: dict[int, float] = {}
        k = 60  # constante padrão do Reciprocal Rank Fusion

        vetor = self.embedder.consulta(consulta)
        with self._lock:
            vec_rows = self._db.execute(
                "SELECT rowid, distance FROM trechos_vec WHERE embedding MATCH ? AND k = ? ORDER BY distance",
                (sqlite_vec.serialize_float32(vetor), candidatos),
            ).fetchall()
            fts_rows: list[sqlite3.Row] = []
            termos = [t for t in re.findall(r"\w+", consulta.lower()) if len(t) > 2]
            if termos:
                expr = " OR ".join(f'"{t}"' for t in termos)
                fts_rows = self._db.execute(
                    "SELECT rowid FROM trechos_fts WHERE trechos_fts MATCH ? ORDER BY rank LIMIT ?",
                    (expr, candidatos),
                ).fetchall()
        for pos, r in enumerate(vec_rows):
            rrf[r[0]] = rrf.get(r[0], 0.0) + 1.0 / (k + pos + 1)
        for pos, r in enumerate(fts_rows):
            rrf[r[0]] = rrf.get(r[0], 0.0) + 1.0 / (k + pos + 1)
        if not rrf:
            return []

        ids = sorted(rrf, key=rrf.get, reverse=True)
        marcadores = ",".join("?" * len(ids))
        with self._lock:
            linhas = self._db.execute(
                f"SELECT t.id, t.documento_id, t.secao, t.texto, d.titulo, d.caminho, d.setor, d.origem, d.status "
                f"FROM trechos t JOIN documentos d ON d.id = t.documento_id WHERE t.id IN ({marcadores})",
                ids,
            ).fetchall()
        por_id = {r["id"]: r for r in linhas}
        saida: list[Resultado] = []
        for tid in ids:
            r = por_id.get(tid)
            if r is None or r["status"] not in status_aceitos:
                continue
            if setor and (r["setor"] or "").lower() != setor.lower():
                continue
            if origem and r["origem"] != origem:
                continue
            saida.append(
                Resultado(
                    trecho_id=tid,
                    documento_id=r["documento_id"],
                    titulo=r["titulo"],
                    caminho=r["caminho"],
                    setor=r["setor"],
                    origem=r["origem"],
                    status=r["status"],
                    secao=r["secao"],
                    texto=r["texto"],
                    pontuacao=round(rrf[tid], 5),
                )
            )
            if len(saida) >= limite:
                break
        return saida

    def _doc(self, r: sqlite3.Row) -> Documento:
        return Documento(
            id=r["id"],
            caminho=r["caminho"],
            titulo=r["titulo"],
            setor=r["setor"],
            origem=r["origem"],
            status=r["status"],
            autor=r["autor"],
            tags=json.loads(r["tags"]),
            criado_em=r["criado_em"],
            atualizado_em=r["atualizado_em"],
            trechos=r["n"],
        )

    def listar(
        self, *, setor: str | None = None, origem: str | None = None, status: str | None = None
    ) -> list[Documento]:
        sql = (
            "SELECT d.*, (SELECT COUNT(*) FROM trechos t WHERE t.documento_id=d.id) AS n "
            "FROM documentos d WHERE 1=1"
        )
        args: list[str] = []
        if setor:
            sql += " AND lower(d.setor)=lower(?)"
            args.append(setor)
        if origem:
            sql += " AND d.origem=?"
            args.append(origem)
        if status:
            sql += " AND d.status=?"
            args.append(status)
        sql += " ORDER BY d.atualizado_em DESC"
        with self._lock:
            return [self._doc(r) for r in self._db.execute(sql, args).fetchall()]

    def obter(self, doc_id: int) -> tuple[Documento, str] | None:
        with self._lock:
            r = self._db.execute(
                "SELECT d.*, (SELECT COUNT(*) FROM trechos t WHERE t.documento_id=d.id) AS n "
                "FROM documentos d WHERE d.id=?",
                (doc_id,),
            ).fetchone()
        return (self._doc(r), r["conteudo"]) if r else None

    def caminhos(self, origem: str = "documento") -> set[str]:
        with self._lock:
            return {r[0] for r in self._db.execute("SELECT caminho FROM documentos WHERE origem=?", (origem,))}

    def fechar(self) -> None:
        self._db.close()
