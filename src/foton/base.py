"""Base de conhecimento: SQLite + sqlite-vec (vetores) + FTS5 (palavras).

Tudo fica em um único arquivo .db, fácil de copiar para backup.
A busca é híbrida: une o resultado por significado (vetores) com o
resultado por palavras (FTS5) usando Reciprocal Rank Fusion.

Hierarquia do conhecimento (igual para todos os cofres):
    cofre  >  setor  >  atribuição
    ex.: administrativo > financeiro > contas a pagar
(paralelo com o Brainiac da Softcom: cofre > squad > produto)

Concorrência: as ferramentas MCP rodam no pool de threads do SDK, fora do
laço principal. A parte cara (embedding) roda fora de qualquer trava, com
no máximo N cálculos simultâneos. As consultas SQL (< 1 ms cada) usam uma
conexão de leitura com trava própria, e as escritas outra conexão, então
uma gravação longa não bloqueia as buscas (modo WAL). Medido: uma conexão
por thread ficou ~10x mais lenta com 15 threads, por disputa nas travas
internas do WAL dentro do mesmo processo.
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
from typing import Iterable, Sequence

import sqlite_vec

from .embeddings import Embedder
from .trechos import Trecho

STATUS_APROVADO = "aprovado"
STATUS_PENDENTE = "pendente"
STATUS_REJEITADO = "rejeitado"
COFRE_PADRAO = "administrativo"


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def normalizar(nome: str | None) -> str | None:
    """'Contas a Pagar' -> 'contas-a-pagar'. Usado para cofre/setor/atribuição."""
    if nome is None:
        return None
    import unicodedata

    t = unicodedata.normalize("NFKD", str(nome)).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t or None


@dataclass
class Resultado:
    trecho_id: int
    documento_id: int
    titulo: str
    caminho: str
    cofre: str
    setor: str | None
    atribuicao: str | None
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
    cofre: str
    setor: str | None
    atribuicao: str | None
    origem: str
    status: str
    autor: str | None
    tags: list[str] = field(default_factory=list)
    criado_em: str = ""
    atualizado_em: str = ""
    trechos: int = 0


class Base:
    def __init__(self, caminho: Path | str, embedder: Embedder, *, max_embeddings_simultaneos: int = 2):
        if str(caminho) == ":memory:":
            raise ValueError("Use um arquivo: conexões de leitura separadas não enxergam um banco em memória")
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.embedder = embedder
        # Limita quantos cálculos de embedding rodam juntos (o modelo já usa
        # várias threads; mais que isso só disputa CPU).
        self._sem_embed = threading.BoundedSemaphore(max(1, max_embeddings_simultaneos))
        self._lock_leitura = threading.Lock()
        self._lock_escrita = threading.Lock()
        self._lock_conexoes = threading.Lock()
        self._conexoes: list[sqlite3.Connection] = []
        self._escrita = self._conectar()
        self._criar_esquema()
        self._db_leitura = self._conectar()

    # --------------------------------------------------------------- conexões
    def _conectar(self) -> sqlite3.Connection:
        db = sqlite3.connect(str(self.caminho), check_same_thread=False, timeout=30)
        db.row_factory = sqlite3.Row
        db.enable_load_extension(True)
        sqlite_vec.load(db)
        db.enable_load_extension(False)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=30000")
        with self._lock_conexoes:
            self._conexoes.append(db)
        return db

    def _ler(self, sql: str, args: Sequence = ()) -> list[sqlite3.Row]:
        with self._lock_leitura:
            return self._db_leitura.execute(sql, args).fetchall()

    def _embed_docs(self, textos: Sequence[str]) -> list[list[float]]:
        with self._sem_embed:
            return self.embedder.documentos(textos)

    def _embed_consulta(self, texto: str) -> list[float]:
        with self._sem_embed:
            return self.embedder.consulta(texto)

    # ------------------------------------------------------------------ esquema
    def _criar_esquema(self) -> None:
        db = self._escrita
        with self._lock_escrita, db:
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
            # Migração v0.1 -> v0.2: hierarquia cofre > setor > atribuição.
            colunas = {r[1] for r in db.execute("PRAGMA table_info(documentos)")}
            if "cofre" not in colunas:
                db.execute(f"ALTER TABLE documentos ADD COLUMN cofre TEXT NOT NULL DEFAULT '{COFRE_PADRAO}'")
            if "atribuicao" not in colunas:
                db.execute("ALTER TABLE documentos ADD COLUMN atribuicao TEXT")
            db.execute("CREATE INDEX IF NOT EXISTS documentos_hier ON documentos(cofre, setor, atribuicao)")
            db.execute("CREATE INDEX IF NOT EXISTS documentos_autor ON documentos(autor, origem, criado_em)")
            # v0.3: portal web (pessoas, sessões e nomes de exibição da hierarquia).
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS rotulos (
                    tipo TEXT NOT NULL,          -- cofre | setor | atribuicao
                    chave TEXT NOT NULL,         -- valor normalizado (ex.: contas-a-pagar)
                    nome TEXT NOT NULL,          -- como a equipe escreve (ex.: Contas a pagar)
                    PRIMARY KEY (tipo, chave)
                );
                CREATE TABLE IF NOT EXISTS usuarios (
                    email TEXT PRIMARY KEY,
                    nome TEXT NOT NULL,
                    senha TEXT NOT NULL,         -- scrypt$n$r$p$sal$hash
                    cofres TEXT,                 -- JSON com a lista; NULL = todos
                    ativo INTEGER NOT NULL DEFAULT 1,
                    criado_em TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessoes (
                    id TEXT PRIMARY KEY,         -- sha256 do valor do cookie (o valor não é guardado)
                    email TEXT NOT NULL REFERENCES usuarios(email) ON DELETE CASCADE,
                    criada_em TEXT NOT NULL,
                    expira_em TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS sessoes_email ON sessoes(email);
                """
            )

            modelo = self._meta("modelo")
            if modelo is not None and modelo != self.embedder.nome:
                raise RuntimeError(
                    f"O banco foi indexado com o modelo '{modelo}', mas a configuração usa "
                    f"'{self.embedder.nome}'. Use o mesmo modelo ou apague o banco e ingira de novo."
                )
            tem_vec = db.execute("SELECT 1 FROM sqlite_master WHERE name='trechos_vec'").fetchone()
            precisa_reconstruir = False
            if tem_vec:
                cols_vec = {r[1] for r in db.execute("PRAGMA table_info(trechos_vec)")}
                if "cofre" not in cols_vec:  # banco da v0.1
                    db.execute("DROP TABLE trechos_vec")
                    tem_vec = None
                    precisa_reconstruir = True
            if not tem_vec:
                db.execute(
                    f"CREATE VIRTUAL TABLE trechos_vec USING vec0("
                    f"embedding float[{self.embedder.dimensao}] distance_metric=cosine, cofre text)"
                )
                self._set_meta("modelo", self.embedder.nome)
                self._set_meta("dimensao", str(self.embedder.dimensao))
        if precisa_reconstruir:
            self._reconstruir_vetores()

    def _reconstruir_vetores(self) -> None:
        linhas = self._escrita.execute(
            "SELECT t.id, t.secao, t.texto, d.cofre FROM trechos t JOIN documentos d ON d.id=t.documento_id"
        ).fetchall()
        for i in range(0, len(linhas), 64):
            lote = linhas[i : i + 64]
            vetores = self._embed_docs([f"{r['secao']}\n{r['texto']}" for r in lote])
            with self._lock_escrita, self._escrita as db:
                for r, v in zip(lote, vetores):
                    db.execute(
                        "INSERT INTO trechos_vec(rowid, embedding, cofre) VALUES (?,?,?)",
                        (r["id"], sqlite_vec.serialize_float32(v), r["cofre"]),
                    )

    def _meta(self, chave: str) -> str | None:
        row = self._escrita.execute("SELECT valor FROM meta WHERE chave=?", (chave,)).fetchone()
        return row[0] if row else None

    def _set_meta(self, chave: str, valor: str) -> None:
        self._escrita.execute(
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
        cofre: str = COFRE_PADRAO,
        setor: str | None = None,
        atribuicao: str | None = None,
        origem: str = "documento",
        status: str = STATUS_APROVADO,
        autor: str | None = None,
        tags: list[str] | None = None,
    ) -> tuple[int, bool]:
        """Insere ou atualiza um documento. Devolve (id, mudou)."""
        rotulos = [("cofre", cofre), ("setor", setor), ("atribuicao", atribuicao)]
        cofre = normalizar(cofre) or COFRE_PADRAO
        setor, atribuicao = normalizar(setor), normalizar(atribuicao)
        self._guardar_rotulos(rotulos)
        h = hash_texto(json.dumps([conteudo, cofre, setor, atribuicao]))
        atual = next(iter(self._ler("SELECT id, hash FROM documentos WHERE caminho=?", (caminho,))), None)
        if atual and atual["hash"] == h:
            return atual["id"], False
        # O embedding (parte cara) é calculado fora da trava de escrita.
        vetores = self._embed_docs([f"{t.secao}\n{t.texto}" for t in trechos]) if trechos else []
        agora = _agora()
        with self._lock_escrita, self._escrita as db:
            atual = db.execute("SELECT id FROM documentos WHERE caminho=?", (caminho,)).fetchone()
            valores = (titulo, cofre, setor, atribuicao, origem, status, autor, json.dumps(tags or []), h, conteudo)
            if atual:
                doc_id = atual["id"]
                self._apagar_trechos(doc_id)
                db.execute(
                    "UPDATE documentos SET titulo=?, cofre=?, setor=?, atribuicao=?, origem=?, status=?, autor=?, "
                    "tags=?, hash=?, conteudo=?, atualizado_em=? WHERE id=?",
                    (*valores, agora, doc_id),
                )
            else:
                cur = db.execute(
                    "INSERT INTO documentos(titulo, cofre, setor, atribuicao, origem, status, autor, tags, hash, "
                    "conteudo, caminho, criado_em, atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (*valores, caminho, agora, agora),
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
                    "INSERT INTO trechos_vec(rowid, embedding, cofre) VALUES (?,?,?)",
                    (tid, sqlite_vec.serialize_float32(v), cofre),
                )
            return doc_id, True

    def _guardar_rotulos(self, pares: Iterable[tuple[str, str | None]]) -> None:
        """Guarda o nome de exibição quando a equipe escreveu algo além do slug
        (acento, maiúscula, espaço). "contas-a-pagar" sozinho não sobrescreve
        um "Contas a pagar" já guardado."""
        novos = [(t, normalizar(v), str(v).strip()) for t, v in pares
                 if v and normalizar(v) and str(v).strip() != normalizar(v)]
        if not novos:
            return
        with self._lock_escrita, self._escrita as db:
            db.executemany(
                "INSERT INTO rotulos(tipo, chave, nome) VALUES (?,?,?) "
                "ON CONFLICT(tipo, chave) DO UPDATE SET nome=excluded.nome",
                novos,
            )

    def rotulos(self) -> dict[tuple[str, str], str]:
        return {(r["tipo"], r["chave"]): r["nome"] for r in self._ler("SELECT tipo, chave, nome FROM rotulos")}

    def _apagar_trechos(self, doc_id: int) -> None:
        ids = [r[0] for r in self._escrita.execute("SELECT id FROM trechos WHERE documento_id=?", (doc_id,))]
        for tid in ids:
            self._escrita.execute("DELETE FROM trechos_fts WHERE rowid=?", (tid,))
            self._escrita.execute("DELETE FROM trechos_vec WHERE rowid=?", (tid,))
        self._escrita.execute("DELETE FROM trechos WHERE documento_id=?", (doc_id,))

    def remover_documento(self, caminho: str) -> bool:
        with self._lock_escrita, self._escrita as db:
            row = db.execute("SELECT id FROM documentos WHERE caminho=?", (caminho,)).fetchone()
            if not row:
                return False
            self._apagar_trechos(row["id"])
            db.execute("DELETE FROM documentos WHERE id=?", (row["id"],))
            return True

    def definir_status(self, doc_id: int, status: str) -> bool:
        with self._lock_escrita, self._escrita as db:
            cur = db.execute("UPDATE documentos SET status=?, atualizado_em=? WHERE id=?", (status, _agora(), doc_id))
            return cur.rowcount > 0

    # ------------------------------------------------------------------ leitura
    def buscar(
        self,
        consulta: str,
        *,
        limite: int = 5,
        cofres: Iterable[str] | None = None,
        setor: str | None = None,
        atribuicao: str | None = None,
        status_aceitos: tuple[str, ...] = (STATUS_APROVADO, STATUS_PENDENTE),
        origem: str | None = None,
    ) -> list[Resultado]:
        """Busca híbrida. `cofres=None` busca em todos; lista vazia não busca em nenhum."""
        cofres_l = None if cofres is None else sorted({c for c in (normalizar(c) for c in cofres) if c})
        if cofres_l is not None and not cofres_l:
            return []
        setor, atribuicao = normalizar(setor), normalizar(atribuicao)
        filtrado = bool(setor or atribuicao or origem or len(status_aceitos) < 2)
        candidatos = max(limite * (10 if filtrado else 5), 30)
        k = 60  # constante padrão do Reciprocal Rank Fusion
        rrf: dict[int, float] = {}

        vetor = self._embed_consulta(consulta)
        sql_vec = "SELECT rowid FROM trechos_vec WHERE embedding MATCH ? AND k = ?"
        args_vec: list = [sqlite_vec.serialize_float32(vetor), candidatos]
        if cofres_l is not None:
            sql_vec += f" AND cofre IN ({','.join('?' * len(cofres_l))})"
            args_vec += cofres_l
        vec_rows = self._ler(sql_vec + " ORDER BY distance", args_vec)

        # FTS: filtra tudo direto no SQL.
        fts_rows: list[sqlite3.Row] = []
        termos = [t for t in re.findall(r"\w+", consulta.lower()) if len(t) > 2]
        if termos:
            sql = (
                "SELECT f.rowid FROM trechos_fts f JOIN trechos t ON t.id=f.rowid "
                "JOIN documentos d ON d.id=t.documento_id WHERE trechos_fts MATCH ?"
            )
            args: list = [" OR ".join(f'"{t}"' for t in termos)]
            sql, args = self._filtros(sql, args, cofres_l, setor, atribuicao, status_aceitos, origem)
            fts_rows = self._ler(sql + " ORDER BY f.rank LIMIT ?", (*args, candidatos))

        for pos, r in enumerate(vec_rows):
            rrf[r[0]] = rrf.get(r[0], 0.0) + 1.0 / (k + pos + 1)
        for pos, r in enumerate(fts_rows):
            rrf[r[0]] = rrf.get(r[0], 0.0) + 1.0 / (k + pos + 1)
        if not rrf:
            return []

        ids = sorted(rrf, key=rrf.get, reverse=True)
        sql = (
            "SELECT t.id, t.documento_id, t.secao, t.texto, d.titulo, d.caminho, d.cofre, d.setor, d.atribuicao, "
            f"d.origem, d.status FROM trechos t JOIN documentos d ON d.id = t.documento_id "
            f"WHERE t.id IN ({','.join('?' * len(ids))})"
        )
        sql, args = self._filtros(sql, list(ids), cofres_l, setor, atribuicao, status_aceitos, origem)
        por_id = {r["id"]: r for r in self._ler(sql, args)}
        saida: list[Resultado] = []
        for tid in ids:
            r = por_id.get(tid)
            if r is None:
                continue
            saida.append(
                Resultado(
                    trecho_id=tid,
                    documento_id=r["documento_id"],
                    titulo=r["titulo"],
                    caminho=r["caminho"],
                    cofre=r["cofre"],
                    setor=r["setor"],
                    atribuicao=r["atribuicao"],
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

    @staticmethod
    def _filtros(sql, args, cofres, setor, atribuicao, status_aceitos, origem):
        if cofres is not None:
            sql += f" AND d.cofre IN ({','.join('?' * len(cofres))})"
            args += cofres
        if setor:
            sql += " AND d.setor=?"
            args.append(setor)
        if atribuicao:
            sql += " AND d.atribuicao=?"
            args.append(atribuicao)
        if origem:
            sql += " AND d.origem=?"
            args.append(origem)
        sql += f" AND d.status IN ({','.join('?' * len(status_aceitos))})"
        args += list(status_aceitos)
        return sql, args

    def _doc(self, r: sqlite3.Row) -> Documento:
        return Documento(
            id=r["id"],
            caminho=r["caminho"],
            titulo=r["titulo"],
            cofre=r["cofre"],
            setor=r["setor"],
            atribuicao=r["atribuicao"],
            origem=r["origem"],
            status=r["status"],
            autor=r["autor"],
            tags=json.loads(r["tags"]),
            criado_em=r["criado_em"],
            atualizado_em=r["atualizado_em"],
            trechos=r["n"],
        )

    def listar(
        self,
        *,
        cofres: Iterable[str] | None = None,
        setor: str | None = None,
        atribuicao: str | None = None,
        origem: str | None = None,
        status: str | None = None,
    ) -> list[Documento]:
        sql = (
            "SELECT d.*, (SELECT COUNT(*) FROM trechos t WHERE t.documento_id=d.id) AS n "
            "FROM documentos d WHERE 1=1"
        )
        args: list = []
        if cofres is not None:
            cofres_l = [normalizar(c) for c in cofres]
            sql += f" AND d.cofre IN ({','.join('?' * len(cofres_l))})" if cofres_l else " AND 0"
            args += cofres_l
        for coluna, valor in (("setor", normalizar(setor)), ("atribuicao", normalizar(atribuicao))):
            if valor:
                sql += f" AND d.{coluna}=?"
                args.append(valor)
        if origem:
            sql += " AND d.origem=?"
            args.append(origem)
        if status:
            sql += " AND d.status=?"
            args.append(status)
        sql += " ORDER BY d.cofre, d.setor, d.atribuicao, d.titulo"
        return [self._doc(r) for r in self._ler(sql, args)]

    def estrutura(self, cofres: Iterable[str] | None = None) -> list[dict]:
        """Árvore cofre > setor > atribuição com a contagem de documentos."""
        sql = (
            "SELECT cofre, setor, atribuicao, COUNT(*) AS documentos, "
            "SUM(origem='aprendizado' AND status='pendente') AS pendentes "
            "FROM documentos WHERE status != 'rejeitado'"
        )
        args: list = []
        if cofres is not None:
            cofres_l = [normalizar(c) for c in cofres]
            sql += f" AND cofre IN ({','.join('?' * len(cofres_l))})" if cofres_l else " AND 0"
            args += cofres_l
        sql += " GROUP BY cofre, setor, atribuicao ORDER BY cofre, setor, atribuicao"
        arvore: dict[str, dict] = {}
        for r in self._ler(sql, args):
            c = arvore.setdefault(r["cofre"], {"cofre": r["cofre"], "documentos": 0, "setores": {}})
            c["documentos"] += r["documentos"]
            s = c["setores"].setdefault(r["setor"], {"setor": r["setor"], "documentos": 0, "atribuicoes": []})
            s["documentos"] += r["documentos"]
            s["atribuicoes"].append(
                {"atribuicao": r["atribuicao"], "documentos": r["documentos"], "pendentes": r["pendentes"] or 0}
            )
        return [{**c, "setores": list(c["setores"].values())} for c in arvore.values()]

    def obter(self, doc_id: int) -> tuple[Documento, str] | None:
        r = next(iter(self._ler(
            "SELECT d.*, (SELECT COUNT(*) FROM trechos t WHERE t.documento_id=d.id) AS n "
            "FROM documentos d WHERE d.id=?",
            (doc_id,),
        )), None)
        return (self._doc(r), r["conteudo"]) if r else None

    # ------------------------------------------------------- usuários (portal)
    def salvar_usuario(self, email: str, nome: str, senha_hash: str, cofres: list[str] | None) -> None:
        cofres_j = None if cofres is None else json.dumps(sorted({normalizar(c) for c in cofres if normalizar(c)}))
        with self._lock_escrita, self._escrita as db:
            db.execute(
                "INSERT INTO usuarios(email, nome, senha, cofres, ativo, criado_em) VALUES (?,?,?,?,1,?) "
                "ON CONFLICT(email) DO UPDATE SET nome=excluded.nome, senha=excluded.senha, "
                "cofres=excluded.cofres, ativo=1",
                (email.strip().lower(), nome.strip(), senha_hash, cofres_j, _agora()),
            )
            # trocar a senha encerra as sessões abertas
            db.execute("DELETE FROM sessoes WHERE email=?", (email.strip().lower(),))

    def usuario(self, email: str) -> dict | None:
        r = next(iter(self._ler("SELECT * FROM usuarios WHERE email=?", (email.strip().lower(),))), None)
        if not r:
            return None
        return {"email": r["email"], "nome": r["nome"], "senha": r["senha"], "ativo": bool(r["ativo"]),
                "cofres": None if r["cofres"] is None else json.loads(r["cofres"])}

    def usuarios(self) -> list[dict]:
        return [
            {"email": r["email"], "nome": r["nome"], "ativo": bool(r["ativo"]),
             "cofres": None if r["cofres"] is None else json.loads(r["cofres"])}
            for r in self._ler("SELECT email, nome, ativo, cofres FROM usuarios ORDER BY email")
        ]

    def desativar_usuario(self, email: str) -> bool:
        with self._lock_escrita, self._escrita as db:
            cur = db.execute("UPDATE usuarios SET ativo=0 WHERE email=?", (email.strip().lower(),))
            db.execute("DELETE FROM sessoes WHERE email=?", (email.strip().lower(),))
            return cur.rowcount > 0

    def criar_sessao(self, sessao_hash: str, email: str, expira_em: str) -> None:
        with self._lock_escrita, self._escrita as db:
            db.execute("DELETE FROM sessoes WHERE expira_em < ?", (_agora(),))
            db.execute(
                "INSERT INTO sessoes(id, email, criada_em, expira_em) VALUES (?,?,?,?)",
                (sessao_hash, email, _agora(), expira_em),
            )

    def sessao(self, sessao_hash: str) -> dict | None:
        r = next(iter(self._ler(
            "SELECT u.email, u.nome, u.cofres FROM sessoes s JOIN usuarios u ON u.email=s.email "
            "WHERE s.id=? AND s.expira_em > ? AND u.ativo=1",
            (sessao_hash, _agora()),
        )), None)
        if not r:
            return None
        return {"email": r["email"], "nome": r["nome"],
                "cofres": None if r["cofres"] is None else json.loads(r["cofres"])}

    def encerrar_sessao(self, sessao_hash: str) -> None:
        with self._lock_escrita, self._escrita as db:
            db.execute("DELETE FROM sessoes WHERE id=?", (sessao_hash,))

    def aprendizados_desde(self, autor: str, desde_iso: str) -> int:
        return self._ler(
            "SELECT COUNT(*) FROM documentos WHERE autor=? AND origem='aprendizado' AND criado_em >= ?",
            (autor, desde_iso),
        )[0][0]

    def caminhos(self, origem: str = "documento") -> set[str]:
        return {r[0] for r in self._ler("SELECT caminho FROM documentos WHERE origem=?", (origem,))}

    def fechar(self) -> None:
        with self._lock_conexoes:
            for db in self._conexoes:
                try:
                    db.close()
                except sqlite3.Error:
                    pass
            self._conexoes.clear()

