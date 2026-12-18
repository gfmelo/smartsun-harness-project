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

from . import permissoes as _perm
from . import segredos
from .empresas import EmpresaNaoLicenciada, cnpj_valido, formatar_cnpj, mensagem_licenca, so_digitos
from .base_agentes import AgentesMixin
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


Selecao = tuple  # (nos, documentos): ver clausula_selecao


def clausula_selecao(selecao, alias: str = "d.") -> tuple[str, list]:
    """Filtro SQL da seleção de um agente cadastrado: nós (cofre, setor?, atribuição?) e ids de
    documentos. None = sem filtro; seleção vazia = nada."""
    if selecao is None:
        return "", []
    nos, documentos = selecao
    partes, args = [], []
    for c, st, at in nos or ():
        cond, a = [f"{alias}cofre=?"], [c]
        if st:
            cond.append(f"{alias}setor=?"); a.append(st)
        if at:
            cond.append(f"{alias}atribuicao=?"); a.append(at)
        partes.append("(" + " AND ".join(cond) + ")"); args += a
    ids = sorted(documentos or ())
    if ids:
        partes.append(f"{alias}id IN ({','.join('?' * len(ids))})"); args += ids
    return (" AND (" + " OR ".join(partes) + ")" if partes else " AND 0"), args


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
    empresa: str | None = None  # CNPJ (14 dígitos) da empresa licenciada a que a informação pertence


class Base(AgentesMixin):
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
            # v0.3: papéis, acesso por cofre/setor/atribuição, tokens de agente por usuário, auditoria.
            cols_u = {r[1] for r in db.execute("PRAGMA table_info(usuarios)")}
            if "papel" not in cols_u:
                db.execute("ALTER TABLE usuarios ADD COLUMN papel TEXT NOT NULL DEFAULT 'membro'")
            if "acesso" not in cols_u:
                db.execute("ALTER TABLE usuarios ADD COLUMN acesso TEXT")
                for r in db.execute("SELECT email, cofres FROM usuarios WHERE cofres IS NOT NULL").fetchall():
                    db.execute(
                        "UPDATE usuarios SET acesso=? WHERE email=?",
                        (json.dumps([{"cofre": c} for c in json.loads(r["cofres"])]), r["email"]),
                    )
            if "permissoes" not in cols_u:
                # v0.9: uma flag por área do portal. NULL = padrão de membro (permissoes.PADRAO_MEMBRO),
                # que não inclui criar agentes: os membros antigos perdem só isso.
                db.execute("ALTER TABLE usuarios ADD COLUMN permissoes TEXT")
            if not db.execute("SELECT 1 FROM usuarios WHERE papel='admin'").fetchone():
                # sem nenhum admin (banco antigo): o usuário mais antigo vira admin
                db.execute(
                    "UPDATE usuarios SET papel='admin' WHERE email=(SELECT email FROM usuarios ORDER BY criado_em LIMIT 1)"
                )
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS oauth_clientes (
                    client_id TEXT PRIMARY KEY,
                    nome TEXT NOT NULL,
                    redirect_uris TEXT NOT NULL,    -- JSON; o retorno precisa coincidir exatamente
                    ativo INTEGER NOT NULL DEFAULT 1,
                    criado_em TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS oauth_pedidos (   -- /authorize aguardando login e consentimento
                    id TEXT PRIMARY KEY,
                    client_id TEXT NOT NULL,
                    params TEXT NOT NULL,           -- JSON: state, scopes, code_challenge, redirect_uri...
                    expira_em TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS oauth_codigos (
                    hash TEXT PRIMARY KEY,          -- sha256 do código
                    client_id TEXT NOT NULL,
                    email TEXT NOT NULL,
                    dados TEXT NOT NULL,            -- JSON: scopes, code_challenge, redirect_uri, resource
                    expira_em REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS oauth_conexoes (  -- um consentimento = uma conexão (revogável)
                    id INTEGER PRIMARY KEY,
                    client_id TEXT NOT NULL,
                    email TEXT NOT NULL REFERENCES usuarios(email) ON DELETE CASCADE,
                    escopos TEXT NOT NULL,          -- JSON
                    resource TEXT,
                    criado_em TEXT NOT NULL,
                    ultimo_uso TEXT,
                    revogada_em TEXT
                );
                CREATE INDEX IF NOT EXISTS oauth_conexoes_email ON oauth_conexoes(email);
                CREATE TABLE IF NOT EXISTS oauth_tokens (
                    hash TEXT PRIMARY KEY,          -- sha256 do token (o valor não é guardado)
                    tipo TEXT NOT NULL,             -- access | refresh
                    conexao_id INTEGER NOT NULL REFERENCES oauth_conexoes(id) ON DELETE CASCADE,
                    expira_em INTEGER,              -- epoch (s)
                    revogado INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS oauth_tokens_conexao ON oauth_tokens(conexao_id);
                CREATE TABLE IF NOT EXISTS auditoria (
                    id INTEGER PRIMARY KEY,
                    quando TEXT NOT NULL,
                    ator TEXT NOT NULL,             -- e-mail, "cli" ou nome do agente
                    acao TEXT NOT NULL,             -- ex.: token.criar, token.revogar, usuario.atualizar
                    alvo TEXT,
                    detalhes TEXT                   -- JSON
                );
                CREATE INDEX IF NOT EXISTS auditoria_quando ON auditoria(quando);
                """
            )
            cols_k = {r[1] for r in db.execute("PRAGMA table_info(oauth_clientes)")}
            if "cadastro" not in cols_k:
                db.execute("ALTER TABLE oauth_clientes ADD COLUMN cadastro TEXT NOT NULL DEFAULT 'admin'")
            if "aprovado_em" not in cols_k:
                # registro com aprovação (v0.4): quem aprovou um aplicativo que se registrou sozinho
                db.execute("ALTER TABLE oauth_clientes ADD COLUMN aprovado_em TEXT")
                db.execute("ALTER TABLE oauth_clientes ADD COLUMN aprovado_por TEXT")

            # v0.10: empresas licenciadas; a informação fica ligada a uma delas (CNPJ).
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS empresas (
                    cnpj TEXT PRIMARY KEY,       -- 14 dígitos, sem pontuação
                    razao_social TEXT NOT NULL,
                    apelido TEXT,                -- nome curto que os agentes podem usar (ex.: mata-redonda)
                    ativa INTEGER NOT NULL DEFAULT 1,
                    criada_em TEXT NOT NULL
                );
                """
            )
            if "empresa" not in {r[1] for r in db.execute("PRAGMA table_info(documentos)")}:
                db.execute("ALTER TABLE documentos ADD COLUMN empresa TEXT")
            db.execute("CREATE INDEX IF NOT EXISTS documentos_empresa ON documentos(empresa)")

            self._criar_esquema_agentes(db)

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
        empresa: str | None = None,
    ) -> tuple[int, bool]:
        """Insere ou atualiza um documento. Devolve (id, mudou).

        Recusa texto com cara de credencial (v0.6): o Fóton nunca guarda segredos."""
        segredos.exigir_sem_segredo(titulo, "título")
        segredos.exigir_sem_segredo(conteudo, "conteúdo")
        for t in tags or []:
            segredos.exigir_sem_segredo(str(t), "tags")
        rotulos = [("cofre", cofre), ("setor", setor), ("atribuicao", atribuicao)]
        cofre = normalizar(cofre) or COFRE_PADRAO
        setor, atribuicao = normalizar(setor), normalizar(atribuicao)
        self._guardar_rotulos(rotulos)
        empresa = so_digitos(empresa) or None  # já resolvida por resolver_empresa
        h = hash_texto(json.dumps([conteudo, cofre, setor, atribuicao] + ([empresa] if empresa else [])))
        atual = next(iter(self._ler("SELECT id, hash FROM documentos WHERE caminho=?", (caminho,))), None)
        if atual and atual["hash"] == h:
            return atual["id"], False
        # O embedding (parte cara) é calculado fora da trava de escrita.
        vetores = self._embed_docs([f"{t.secao}\n{t.texto}" for t in trechos]) if trechos else []
        agora = _agora()
        with self._lock_escrita, self._escrita as db:
            atual = db.execute("SELECT id FROM documentos WHERE caminho=?", (caminho,)).fetchone()
            valores = (titulo, cofre, setor, atribuicao, origem, status, autor, json.dumps(tags or []), h, conteudo, empresa)
            if atual:
                doc_id = atual["id"]
                self._apagar_trechos(doc_id)
                db.execute(
                    "UPDATE documentos SET titulo=?, cofre=?, setor=?, atribuicao=?, origem=?, status=?, autor=?, "
                    "tags=?, hash=?, conteudo=?, empresa=?, atualizado_em=? WHERE id=?",
                    (*valores, agora, doc_id),
                )
            else:
                cur = db.execute(
                    "INSERT INTO documentos(titulo, cofre, setor, atribuicao, origem, status, autor, tags, hash, "
                    "conteudo, empresa, caminho, criado_em, atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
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

    # ------------------------------------------------------------------ empresas licenciadas (v0.10)
    @staticmethod
    def _empresa_dict(r: sqlite3.Row) -> dict:
        return {"cnpj": r["cnpj"], "cnpj_formatado": formatar_cnpj(r["cnpj"]), "razao_social": r["razao_social"],
                "apelido": r["apelido"], "ativa": bool(r["ativa"]), "criada_em": r["criada_em"]}

    def empresas(self, so_ativas: bool = False) -> list[dict]:
        sql = "SELECT * FROM empresas" + (" WHERE ativa=1" if so_ativas else "") + " ORDER BY razao_social"
        return [self._empresa_dict(r) for r in self._ler(sql)]

    def salvar_empresa(self, cnpj: str, razao_social: str, apelido: str | None = None, ativa: bool = True) -> dict:
        """Cadastra ou atualiza uma empresa licenciada. Recusa CNPJ com dígito verificador errado."""
        d = so_digitos(cnpj)
        if not cnpj_valido(d):
            raise ValueError(f"CNPJ inválido: {cnpj}")
        razao_social = razao_social.strip()
        if len(razao_social) < 3:
            raise ValueError("Informe a razão social")
        apelido = normalizar(apelido) if apelido else None
        with self._lock_escrita, self._escrita as db:
            if apelido:
                outro = db.execute("SELECT cnpj FROM empresas WHERE apelido=? AND cnpj<>?", (apelido, d)).fetchone()
                if outro:
                    raise ValueError(f"O apelido '{apelido}' já é de outra empresa")
            db.execute(
                "INSERT INTO empresas(cnpj, razao_social, apelido, ativa, criada_em) VALUES (?,?,?,?,?) "
                "ON CONFLICT(cnpj) DO UPDATE SET razao_social=excluded.razao_social, apelido=excluded.apelido, "
                "ativa=excluded.ativa",
                (d, razao_social, apelido, 1 if ativa else 0, _agora()),
            )
        return self.empresa(d)  # type: ignore[return-value]

    def empresa(self, chave: str | None) -> dict | None:
        """Acha uma empresa ATIVA por CNPJ (com ou sem pontuação), razão social ou apelido."""
        if not chave or not str(chave).strip():
            return None
        d = so_digitos(chave)
        if len(d) == 14:
            r = next(iter(self._ler("SELECT * FROM empresas WHERE cnpj=?", (d,))), None)
            return self._empresa_dict(r) if r else None
        n = normalizar(chave)
        for r in self._ler("SELECT * FROM empresas WHERE ativa=1"):
            if n and (n == r["apelido"] or n == normalizar(r["razao_social"])):
                return self._empresa_dict(r)
        return None

    def desativar_empresa(self, cnpj: str) -> bool:
        with self._lock_escrita, self._escrita as db:
            return db.execute("UPDATE empresas SET ativa=0 WHERE cnpj=? AND ativa=1", (so_digitos(cnpj),)).rowcount > 0

    def resolver_empresa(self, empresa: str | None, *, cofre: str | None, setor: str | None = None,
                         isentos: Iterable[str] = ("comercial",), contato: str = "") -> str | None:
        """Decide a empresa de uma informação que vai entrar na base. Devolve o CNPJ (ou None) ou levanta
        EmpresaNaoLicenciada com a mensagem de licença. Regras em empresas.py."""
        achada = self.empresa(empresa)
        if achada and achada["ativa"]:
            return achada["cnpj"]
        isentos = {normalizar(i) for i in isentos}
        if normalizar(cofre) in isentos or (setor and normalizar(setor) in isentos):
            return None  # vendedores nunca são bloqueados
        if not self._ler("SELECT 1 FROM empresas LIMIT 1"):
            return None  # cadastro vazio: regra desligada
        raise EmpresaNaoLicenciada(mensagem_licenca(contato))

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
        selecao: Selecao | None = None,
    ) -> list[Resultado]:
        """Busca híbrida. `cofres=None` busca em todos; lista vazia não busca em nenhum."""
        cofres_l = None if cofres is None else sorted({c for c in (normalizar(c) for c in cofres) if c})
        if cofres_l is not None and not cofres_l:
            return []
        setor, atribuicao = normalizar(setor), normalizar(atribuicao)
        filtrado = bool(setor or atribuicao or origem or len(status_aceitos) < 2)
        candidatos = max(limite * (10 if filtrado else 5), 30)
        if selecao is not None:
            candidatos = max(candidatos, limite * 40, 200)  # seleção estreita: busca mais fundo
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
            sql, args = self._filtros(sql, args, cofres_l, setor, atribuicao, status_aceitos, origem, selecao)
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
        sql, args = self._filtros(sql, list(ids), cofres_l, setor, atribuicao, status_aceitos, origem, selecao)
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
    def _filtros(sql, args, cofres, setor, atribuicao, status_aceitos, origem, selecao=None):
        extra, extra_args = clausula_selecao(selecao)
        sql += extra
        args += extra_args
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
            empresa=r["empresa"],
        )

    def listar(
        self,
        *,
        cofres: Iterable[str] | None = None,
        setor: str | None = None,
        atribuicao: str | None = None,
        origem: str | None = None,
        status: str | None = None,
        selecao: Selecao | None = None,
    ) -> list[Documento]:
        sql = (
            "SELECT d.*, (SELECT COUNT(*) FROM trechos t WHERE t.documento_id=d.id) AS n "
            "FROM documentos d WHERE 1=1"
        )
        extra, args = clausula_selecao(selecao)
        sql += extra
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

    def estrutura(self, cofres: Iterable[str] | None = None, selecao: Selecao | None = None) -> list[dict]:
        """Árvore cofre > setor > atribuição com a contagem de documentos."""
        sql = (
            "SELECT cofre, setor, atribuicao, COUNT(*) AS documentos, "
            "SUM(origem='aprendizado' AND status='pendente') AS pendentes "
            "FROM documentos d WHERE status != 'rejeitado'"
        )
        extra, args = clausula_selecao(selecao)
        sql += extra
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
    # ------------------------------------------------------------- usuários
    @staticmethod
    def normalizar_acesso(acesso) -> list[dict] | None:
        """[{cofre, setor?, atribuicao?}] normalizado e sem repetição. None = todos os cofres.
        Também aceita textos "cofre", "cofre/setor" ou "cofre/setor/atribuicao"."""
        if acesso is None:
            return None
        saida: list[dict] = []
        vistos = set()
        for item in acesso:
            if isinstance(item, str):
                partes = (item.split("/") + [None, None])[:3]
                item = {"cofre": partes[0], "setor": partes[1], "atribuicao": partes[2]}
            if not isinstance(item, dict):
                continue
            c, st, at = normalizar(item.get("cofre")), normalizar(item.get("setor")), normalizar(item.get("atribuicao"))
            if not c or (at and not st):
                continue
            chave = (c, st, at)
            if chave in vistos:
                continue
            vistos.add(chave)
            d = {"cofre": c}
            if st:
                d["setor"] = st
            if at:
                d["atribuicao"] = at
            saida.append(d)
        return saida

    @staticmethod
    def _usuario_dict(r: sqlite3.Row, com_senha: bool = False) -> dict:
        acesso = None if r["acesso"] is None else json.loads(r["acesso"])
        papel = r["papel"] or "membro"
        if papel == "admin":
            acesso = None
        d = {
            "email": r["email"],
            "nome": r["nome"],
            "papel": papel,
            "acesso": acesso,
            "cofres": None if acesso is None else sorted({a["cofre"] for a in acesso}),
            "ativo": bool(r["ativo"]),
            "criado_em": r["criado_em"],
        }
        bruto = r["permissoes"] if "permissoes" in r.keys() else None
        d["permissoes"] = None if bruto is None else json.loads(bruto)
        d["permissoes_efetivas"] = [p for p in _perm.TODAS if p in _perm.efetivas(d)]
        if com_senha:
            d["senha"] = r["senha"]
        return d

    def salvar_usuario(
        self,
        email: str,
        nome: str,
        senha_hash: str,
        cofres: list[str] | None = None,
        *,
        acesso: list | None = None,
        papel: str | None = None,
        permissoes: list[str] | None = None,
    ) -> None:
        """Cria ou atualiza (troca a senha e encerra as sessões). `acesso` vale mais que `cofres`.
        papel None: o primeiro usuário sem restrição de acesso vira admin, os demais membro
        (num usuário existente, mantém o papel)."""
        email = email.strip().lower()
        if acesso is None and cofres is not None:
            acesso = [{"cofre": c} for c in cofres]
        acesso_n = self.normalizar_acesso(acesso)
        acesso_j = None if acesso_n is None else json.dumps(acesso_n, ensure_ascii=False)
        cofres_j = None if acesso_n is None else json.dumps(sorted({a["cofre"] for a in acesso_n}))
        if papel not in (None, "admin", "membro"):
            raise ValueError("papel deve ser admin ou membro")
        perm_n = _perm.normalizar(permissoes)
        perm_j = None if perm_n is None else json.dumps(perm_n)
        with self._lock_escrita, self._escrita as db:
            existe = db.execute("SELECT papel FROM usuarios WHERE email=?", (email,)).fetchone()
            if papel is None:
                if existe:
                    papel = existe["papel"]
                else:
                    # o primeiro usuário vira admin, se não vier com acesso restrito
                    tem = db.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone()
                    papel = "membro" if (tem or acesso_n is not None) else "admin"
            db.execute(
                "INSERT INTO usuarios(email, nome, senha, cofres, acesso, papel, permissoes, ativo, criado_em) "
                "VALUES (?,?,?,?,?,?,?,1,?) "
                "ON CONFLICT(email) DO UPDATE SET nome=excluded.nome, senha=excluded.senha, "
                "cofres=excluded.cofres, acesso=excluded.acesso, papel=excluded.papel, "
                "permissoes=COALESCE(excluded.permissoes, usuarios.permissoes), ativo=1",
                (email, nome.strip(), senha_hash, cofres_j, acesso_j, papel, perm_j, _agora()),
            )
            # trocar a senha encerra as sessões abertas
            db.execute("DELETE FROM sessoes WHERE email=?", (email,))

    def atualizar_usuario(
        self,
        email: str,
        *,
        nome: str | None = None,
        papel: str | None = None,
        acesso: list | None | object = ...,
        ativo: bool | None = None,
        senha_hash: str | None = None,
        permissoes: list[str] | None | object = ...,
    ) -> bool:
        """Muda só o que for passado. acesso=None libera todos os cofres; não passar mantém.
        Desativar ou trocar a senha encerra as sessões. Tokens de agente herdam a mudança na hora."""
        email = email.strip().lower()
        sets, args = [], []
        if nome is not None:
            sets.append("nome=?"); args.append(nome.strip())
        if papel is not None:
            if papel not in ("admin", "membro"):
                raise ValueError("papel deve ser admin ou membro")
            sets.append("papel=?"); args.append(papel)
        if acesso is not ...:
            acesso_n = self.normalizar_acesso(acesso)  # type: ignore[arg-type]
            sets.append("acesso=?")
            args.append(None if acesso_n is None else json.dumps(acesso_n, ensure_ascii=False))
            sets.append("cofres=?")
            args.append(None if acesso_n is None else json.dumps(sorted({a["cofre"] for a in acesso_n})))
        if permissoes is not ...:
            perm_n = _perm.normalizar(permissoes)
            sets.append("permissoes=?"); args.append(None if perm_n is None else json.dumps(perm_n))
        if ativo is not None:
            sets.append("ativo=?"); args.append(1 if ativo else 0)
        if senha_hash is not None:
            sets.append("senha=?"); args.append(senha_hash)
        if not sets:
            return self.usuario(email) is not None
        with self._lock_escrita, self._escrita as db:
            if papel == "membro" or ativo is False:
                # não deixa o sistema sem nenhum admin ativo
                outros = db.execute(
                    "SELECT COUNT(*) FROM usuarios WHERE papel='admin' AND ativo=1 AND email<>?", (email,)
                ).fetchone()[0]
                eh_admin = db.execute(
                    "SELECT 1 FROM usuarios WHERE email=? AND papel='admin' AND ativo=1", (email,)
                ).fetchone()
                if eh_admin and outros == 0:
                    raise ValueError("É preciso manter pelo menos um admin ativo")
            cur = db.execute(f"UPDATE usuarios SET {', '.join(sets)} WHERE email=?", (*args, email))
            if ativo is False or senha_hash is not None:
                db.execute("DELETE FROM sessoes WHERE email=?", (email,))
            return cur.rowcount > 0

    def usuario(self, email: str) -> dict | None:
        r = next(iter(self._ler("SELECT * FROM usuarios WHERE email=?", (email.strip().lower(),))), None)
        return self._usuario_dict(r, com_senha=True) if r else None

    def usuarios(self) -> list[dict]:
        return [self._usuario_dict(r) for r in self._ler("SELECT * FROM usuarios ORDER BY email")]

    def desativar_usuario(self, email: str) -> bool:
        return self.atualizar_usuario(email, ativo=False)

    # ------------------------------------------------------------------ OAuth
    # A lógica do protocolo fica em oauth.py; aqui só o armazenamento.

    def salvar_oauth_cliente(self, client_id: str, nome: str, redirect_uris: list[str], ativo: bool = True,
                             cadastro: str = "admin", aprovado_por: str | None = None) -> None:
        """cadastro: "admin" (cadastrado por um admin) ou "automatico" (registro dinâmico, RFC 7591).
        Ao atualizar, a origem (`cadastro`) é mantida; salvar ativo com `aprovado_por` conta como aprovação."""
        if cadastro not in ("admin", "automatico"):
            raise ValueError("cadastro deve ser admin ou automatico")
        client_id = client_id.strip()
        if not re.fullmatch(r"[\w.\-]{3,80}", client_id):
            raise ValueError("client_id: 3 a 80 letras, números, ponto, hífen ou _")
        uris = [u.strip() for u in redirect_uris if u and u.strip()]
        if not uris:
            raise ValueError("Informe ao menos um redirect_uri")
        for u in uris:
            if not (u.startswith("https://") or u.startswith("http://localhost") or u.startswith("http://127.0.0.1")):
                raise ValueError(f"redirect_uri deve ser HTTPS ou loopback: {u}")
        aprovado_em = _agora() if (ativo and aprovado_por) else None
        with self._lock_escrita, self._escrita as db:
            db.execute(
                "INSERT INTO oauth_clientes(client_id, nome, redirect_uris, ativo, criado_em, cadastro, aprovado_em, aprovado_por) "
                "VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(client_id) DO UPDATE SET nome=excluded.nome, redirect_uris=excluded.redirect_uris, "
                "ativo=excluded.ativo, aprovado_em=COALESCE(oauth_clientes.aprovado_em, excluded.aprovado_em), "
                "aprovado_por=COALESCE(oauth_clientes.aprovado_por, excluded.aprovado_por)",
                (client_id, nome.strip() or client_id, json.dumps(uris), 1 if ativo else 0, _agora(), cadastro,
                 aprovado_em, aprovado_por if aprovado_em else None),
            )

    def registrar_oauth_cliente(self, client_id: str, nome: str, redirect_uris: list[str], *, aguardar_aprovacao: bool,
                                max_aguardando: int = 20) -> str:
        """Registro dinâmico (RFC 7591). Devolve o client_id que o aplicativo deve usar.

        Alguns aplicativos (o OpenBot) se registram de novo a cada login sem guardar o client_id.
        Se já existe um cliente automático, ativo ou aguardando, com o mesmo nome e as mesmas URIs
        de retorno (localhost = 127.0.0.1), ele é reaproveitado: a aprovação do admin continua valendo
        e não nasce um pedido novo a cada clique. A URI nova equivalente entra na lista do cliente.
        Com `aguardar_aprovacao`, um cliente novo nasce parado até um admin aprovar. Não sobrescreve
        cliente existente e limita quantos podem ficar aguardando (evita encher o banco)."""
        existente = self._cliente_equivalente(nome, redirect_uris)
        if existente:
            uris = list(dict.fromkeys(existente["redirect_uris"] + [u.strip() for u in redirect_uris if u.strip()]))
            if uris != existente["redirect_uris"]:
                with self._lock_escrita, self._escrita as db:
                    db.execute("UPDATE oauth_clientes SET redirect_uris=? WHERE client_id=?",
                               (json.dumps(uris), existente["client_id"]))
            return existente["client_id"]
        if self.oauth_cliente(client_id.strip()):
            raise ValueError("client_id já cadastrado")
        if aguardar_aprovacao and self.oauth_clientes_aguardando() >= max_aguardando:
            raise ValueError("Muitos aplicativos aguardando aprovação; peça ao administrador")
        self.salvar_oauth_cliente(client_id, nome, redirect_uris, ativo=not aguardar_aprovacao, cadastro="automatico")
        return client_id.strip()

    def _cliente_equivalente(self, nome: str, redirect_uris: list[str]) -> dict | None:
        """Cliente automático não desativado, com o mesmo nome, que já aceita todas as URIs pedidas
        (comparando localhost e 127.0.0.1 como iguais). O mais antigo ganha."""
        def chave(u: str) -> str:
            return re.sub(r"^http://127\.0\.0\.1([:/])", r"http://localhost\1", u.strip())
        pedidas = {chave(u) for u in redirect_uris if u and u.strip()}
        if not pedidas:
            return None
        for r in self._ler("SELECT client_id FROM oauth_clientes WHERE cadastro='automatico' AND nome=? "
                           "ORDER BY criado_em, client_id", ((nome or "").strip(),)):
            c = self.oauth_cliente(r["client_id"])
            if c and c["situacao"] != "desativado" and pedidas <= {chave(u) for u in c["redirect_uris"]}:
                return c
        return None

    def oauth_clientes_aguardando(self) -> int:
        return self._ler("SELECT COUNT(*) FROM oauth_clientes WHERE ativo=0 AND cadastro='automatico' "
                         "AND aprovado_em IS NULL")[0][0]

    def aprovar_oauth_cliente(self, client_id: str, ator: str) -> bool:
        """Libera um cliente (aguardando ou desativado). Quem pediu login antes precisa tentar de novo."""
        with self._lock_escrita, self._escrita as db:
            return db.execute(
                "UPDATE oauth_clientes SET ativo=1, aprovado_em=COALESCE(aprovado_em, ?), "
                "aprovado_por=COALESCE(aprovado_por, ?) WHERE client_id=?",
                (_agora(), ator, client_id),
            ).rowcount > 0

    def oauth_cliente(self, client_id: str) -> dict | None:
        r = next(iter(self._ler("SELECT * FROM oauth_clientes WHERE client_id=?", (client_id,))), None)
        if not r:
            return None
        if r["ativo"]:
            situacao = "ativo"
        elif r["cadastro"] == "automatico" and not r["aprovado_em"]:
            situacao = "aguardando"
        else:
            situacao = "desativado"
        return {"client_id": r["client_id"], "nome": r["nome"], "redirect_uris": json.loads(r["redirect_uris"]),
                "ativo": bool(r["ativo"]), "criado_em": r["criado_em"], "cadastro": r["cadastro"],
                "situacao": situacao, "aprovado_em": r["aprovado_em"], "aprovado_por": r["aprovado_por"]}

    def oauth_clientes(self) -> list[dict]:
        """Aguardando aprovação primeiro, depois por client_id."""
        cl = [self.oauth_cliente(r["client_id"]) for r in self._ler("SELECT client_id FROM oauth_clientes ORDER BY client_id")]
        return sorted(cl, key=lambda c: c["situacao"] != "aguardando")

    def desativar_oauth_cliente(self, client_id: str) -> bool:
        """Desativa o cliente e revoga todas as conexões dele. Aguardando aprovação = recusar: apaga."""
        c = self.oauth_cliente(client_id)
        if c and c["situacao"] == "aguardando":
            with self._lock_escrita, self._escrita as db:
                return db.execute("DELETE FROM oauth_clientes WHERE client_id=? AND ativo=0", (client_id,)).rowcount > 0
        with self._lock_escrita, self._escrita as db:
            ok = db.execute("UPDATE oauth_clientes SET ativo=0 WHERE client_id=?", (client_id,)).rowcount > 0
            ids = [r[0] for r in db.execute(
                "SELECT id FROM oauth_conexoes WHERE client_id=? AND revogada_em IS NULL", (client_id,))]
        for i in ids:
            self.revogar_conexao(i, ator="sistema")
        return ok

    def oauth_criar_pedido(self, client_id: str, params: dict, minutos: int = 10) -> str:
        import secrets
        from datetime import timedelta

        pid = secrets.token_urlsafe(24)
        expira = (datetime.now(timezone.utc) + timedelta(minutes=minutos)).isoformat(timespec="seconds")
        with self._lock_escrita, self._escrita as db:
            db.execute("DELETE FROM oauth_pedidos WHERE expira_em < ?", (_agora(),))
            db.execute("INSERT INTO oauth_pedidos(id, client_id, params, expira_em) VALUES (?,?,?,?)",
                       (pid, client_id, json.dumps(params), expira))
        return pid

    def oauth_pedido(self, pedido_id: str) -> dict | None:
        """Pedido de autorização pendente, para a tela de consentimento."""
        r = next(iter(self._ler(
            "SELECT p.*, c.nome AS cliente_nome, c.cadastro AS cadastro FROM oauth_pedidos p JOIN oauth_clientes c ON c.client_id=p.client_id "
            "WHERE p.id=? AND p.expira_em > ? AND c.ativo=1", (pedido_id or "", _agora()))), None)
        if not r:
            return None
        params = json.loads(r["params"])
        return {"id": r["id"], "client_id": r["client_id"], "cliente_nome": r["cliente_nome"],
                "escopos": params.get("scopes") or [], "redirect_uri": params["redirect_uri"],
                "resource": params.get("resource"), "cadastro": r["cadastro"],
                "expira_em": r["expira_em"], "_params": params}

    def oauth_decidir(self, pedido_id: str, email: str, aprovar: bool) -> str:
        """Fecha o pedido. Devolve a URL de retorno ao cliente: com `code` se aprovado,
        com `error=access_denied` se negado. Levanta ValueError se o pedido não vale mais."""
        import secrets
        import time

        from mcp.server.auth.provider import construct_redirect_uri

        pedido = self.oauth_pedido(pedido_id)
        if not pedido:
            raise ValueError("Pedido de autorização inexistente ou expirado")
        params = pedido["_params"]
        with self._lock_escrita, self._escrita as db:
            db.execute("DELETE FROM oauth_pedidos WHERE id=?", (pedido_id,))
        email = email.strip().lower()
        u = self.usuario(email)
        if not aprovar or not u or not u["ativo"]:
            self.auditar(email, "oauth.negar", pedido["client_id"])
            return construct_redirect_uri(params["redirect_uri"], error="access_denied", state=params.get("state"))
        codigo = secrets.token_urlsafe(32)
        dados = {k: params.get(k) for k in ("scopes", "code_challenge", "redirect_uri",
                                            "redirect_uri_provided_explicitly", "resource")}
        with self._lock_escrita, self._escrita as db:
            db.execute("DELETE FROM oauth_codigos WHERE expira_em < ?", (time.time(),))
            db.execute("INSERT INTO oauth_codigos(hash, client_id, email, dados, expira_em) VALUES (?,?,?,?,?)",
                       (hash_texto(codigo), pedido["client_id"], email, json.dumps(dados), time.time() + 300))
        self.auditar(email, "oauth.autorizar", pedido["client_id"], {"escopos": params.get("scopes")})
        return construct_redirect_uri(params["redirect_uri"], code=codigo, state=params.get("state"))

    def oauth_codigo(self, codigo: str, client_id: str) -> dict | None:
        r = next(iter(self._ler("SELECT * FROM oauth_codigos WHERE hash=? AND client_id=?",
                                (hash_texto(codigo), client_id))), None)
        if not r:
            return None
        return {"code": codigo, "client_id": r["client_id"], "email": r["email"], "expira_em": r["expira_em"],
                **json.loads(r["dados"])}

    def oauth_consumir_codigo(self, codigo: str) -> bool:
        """Uso único: apaga o código. False se já tinha sido usado."""
        with self._lock_escrita, self._escrita as db:
            return db.execute("DELETE FROM oauth_codigos WHERE hash=?", (hash_texto(codigo),)).rowcount > 0

    def oauth_criar_conexao(self, client_id: str, email: str, escopos: list[str], resource: str | None) -> int:
        with self._lock_escrita, self._escrita as db:
            return db.execute(
                "INSERT INTO oauth_conexoes(client_id, email, escopos, resource, criado_em) VALUES (?,?,?,?,?)",
                (client_id, email, json.dumps(escopos), resource, _agora()),
            ).lastrowid

    def oauth_emitir(self, conexao_id: int, tipo: str, expira_em: int | None) -> str:
        import secrets

        valor = ("fta_" if tipo == "access" else "ftr_") + secrets.token_urlsafe(32)
        with self._lock_escrita, self._escrita as db:
            db.execute("INSERT INTO oauth_tokens(hash, tipo, conexao_id, expira_em) VALUES (?,?,?,?)",
                       (hash_texto(valor), tipo, conexao_id, expira_em))
        return valor

    def oauth_token(self, valor: str, tipo: str) -> dict | None:
        """Token válido (não revogado, não expirado, conexão ativa, usuário e cliente ativos)."""
        import time

        r = next(iter(self._ler(
            "SELECT t.expira_em, c.id AS conexao_id, c.client_id, c.email, c.escopos, c.resource, c.ultimo_uso "
            "FROM oauth_tokens t JOIN oauth_conexoes c ON c.id=t.conexao_id "
            "JOIN usuarios u ON u.email=c.email JOIN oauth_clientes k ON k.client_id=c.client_id "
            "WHERE t.hash=? AND t.tipo=? AND t.revogado=0 AND c.revogada_em IS NULL AND u.ativo=1 AND k.ativo=1",
            (hash_texto(valor or ""), tipo))), None)
        if not r or (r["expira_em"] is not None and r["expira_em"] <= time.time()):
            return None
        agora = _agora()
        if tipo == "access" and (not r["ultimo_uso"] or r["ultimo_uso"][:16] != agora[:16]):
            with self._lock_escrita, self._escrita as db:  # no máx. 1 gravação por minuto
                db.execute("UPDATE oauth_conexoes SET ultimo_uso=? WHERE id=?", (agora, r["conexao_id"]))
        return {"conexao_id": r["conexao_id"], "client_id": r["client_id"], "email": r["email"],
                "escopos": json.loads(r["escopos"]), "resource": r["resource"], "expira_em": r["expira_em"]}

    def oauth_token_motivo(self, valor: str, tipo: str = "access") -> tuple[str, str | None]:
        """Por que um token OAuth NÃO vale (para a auditoria e o diagnóstico; nunca devolve o token).
        Devolve (motivo, client_id)."""
        import time

        r = next(iter(self._ler(
            "SELECT t.expira_em, t.revogado, c.revogada_em, c.client_id, u.ativo AS u_ativo, k.ativo AS k_ativo "
            "FROM oauth_tokens t LEFT JOIN oauth_conexoes c ON c.id=t.conexao_id "
            "LEFT JOIN usuarios u ON u.email=c.email LEFT JOIN oauth_clientes k ON k.client_id=c.client_id "
            "WHERE t.hash=? AND t.tipo=?", (hash_texto(valor or ""), tipo))), None)
        if not r:
            return "token desconhecido: não foi emitido por este Fóton ou já foi limpo", None
        cid = r["client_id"]
        if r["revogado"]:
            return "token revogado (já trocado por refresh ou a pessoa saiu)", cid
        if r["revogada_em"]:
            return "conexão revogada", cid
        if r["expira_em"] is not None and r["expira_em"] <= time.time():
            return "token vencido", cid
        if not r["u_ativo"]:
            return "usuário desativado", cid
        if not r["k_ativo"]:
            return "aplicativo desativado ou aguardando aprovação", cid
        return "token válido, mas recusado por outro motivo", cid

    def vinculos_oauth_agentes(self) -> list[dict]:
        """Aplicativos OAuth e o agente a que cada um está vinculado, para o diagnóstico."""
        return [dict(r) for r in self._ler(
            "SELECT k.client_id, k.nome, k.ativo, b.chave AS agente, b.situacao AS agente_situacao "
            "FROM oauth_clientes k LEFT JOIN agentes b ON b.oauth_client_id=k.client_id ORDER BY k.criado_em")]

    def oauth_revogar_token(self, valor: str) -> None:
        with self._lock_escrita, self._escrita as db:
            db.execute("UPDATE oauth_tokens SET revogado=1 WHERE hash=?", (hash_texto(valor),))

    def conexoes(self, email: str | None = None) -> list[dict]:
        import time

        sql = ("SELECT c.*, k.nome AS cliente_nome, k.ativo AS cliente_ativo, "
               "(SELECT MAX(expira_em) FROM oauth_tokens t WHERE t.conexao_id=c.id AND t.tipo='refresh' "
               " AND t.revogado=0) AS refresh_expira "
               "FROM oauth_conexoes c JOIN oauth_clientes k ON k.client_id=c.client_id")
        args: list = []
        if email:
            sql += " WHERE c.email=?"
            args.append(email.strip().lower())
        saida = []
        for r in self._ler(sql + " ORDER BY c.id DESC", args):
            exp = r["refresh_expira"]
            ativo = (r["revogada_em"] is None and bool(r["cliente_ativo"]) and exp is not None and exp > time.time())
            saida.append({
                "id": r["id"], "email": r["email"], "client_id": r["client_id"], "cliente_nome": r["cliente_nome"],
                "escopos": json.loads(r["escopos"]), "criado_em": r["criado_em"], "ultimo_uso": r["ultimo_uso"],
                "expira_em": datetime.fromtimestamp(exp, timezone.utc).isoformat(timespec="seconds") if exp else None,
                "revogada_em": r["revogada_em"], "ativo": ativo,
            })
        return saida

    def revogar_conexao(self, conexao_id: int, email: str | None = None, ator: str | None = None) -> bool:
        """Revoga a conexão (refresh e access). Com `email`, só se a conexão for dessa pessoa."""
        sql = "UPDATE oauth_conexoes SET revogada_em=? WHERE id=? AND revogada_em IS NULL"
        args: list = [_agora(), conexao_id]
        if email:
            sql += " AND email=?"
            args.append(email.strip().lower())
        with self._lock_escrita, self._escrita as db:
            ok = db.execute(sql, args).rowcount > 0
            if ok:
                db.execute("UPDATE oauth_tokens SET revogado=1 WHERE conexao_id=?", (conexao_id,))
        if ok:
            self.auditar(ator or email or "cli", "conexao.revogar", f"conexao:{conexao_id}")
        return ok

    # -------------------------------------------------------------- auditoria
    def auditar(self, ator: str, acao: str, alvo: str | None = None, detalhes: dict | None = None) -> None:
        with self._lock_escrita, self._escrita as db:
            db.execute(
                "INSERT INTO auditoria(quando, ator, acao, alvo, detalhes) VALUES (?,?,?,?,?)",
                (_agora(), ator, acao, alvo, json.dumps(detalhes, ensure_ascii=False) if detalhes else None),
            )

    def auditoria(self, limite: int = 200) -> list[dict]:
        return [
            {"id": r["id"], "quando": r["quando"], "ator": r["ator"], "acao": r["acao"], "alvo": r["alvo"],
             "detalhes": json.loads(r["detalhes"]) if r["detalhes"] else None}
            for r in self._ler("SELECT * FROM auditoria ORDER BY id DESC LIMIT ?", (max(1, min(limite, 1000)),))
        ]

    # ------------------------------------------------------------- manutenção
    def limpar(self, auditoria_dias: int = 365, aguardando_dias: int = 7, conexoes_dias: int = 90) -> dict[str, int]:
        """Apaga o que não serve mais: tokens OAuth vencidos ou revogados, códigos e pedidos
        expirados, sessões vencidas, aplicativos que se registraram e ninguém aprovou em
        `aguardando_dias`, conexões revogadas há mais de `conexoes_dias` e auditoria mais velha
        que `auditoria_dias` (0 = guarda para sempre). Devolve quantas linhas saíram de cada tabela."""
        import time
        from datetime import timedelta

        agora = datetime.now(timezone.utc)
        antes = lambda dias: (agora - timedelta(days=dias)).isoformat(timespec="seconds")  # noqa: E731
        r: dict[str, int] = {}
        with self._lock_escrita, self._escrita as db:
            r["oauth_tokens"] = db.execute(
                "DELETE FROM oauth_tokens WHERE revogado=1 OR (expira_em IS NOT NULL AND expira_em < ?)",
                (time.time(),)).rowcount
            r["oauth_codigos"] = db.execute("DELETE FROM oauth_codigos WHERE expira_em < ?", (time.time(),)).rowcount
            r["oauth_pedidos"] = db.execute("DELETE FROM oauth_pedidos WHERE expira_em < ?", (_agora(),)).rowcount
            r["sessoes"] = db.execute("DELETE FROM sessoes WHERE expira_em < ?", (_agora(),)).rowcount
            r["oauth_conexoes"] = db.execute(
                "DELETE FROM oauth_conexoes WHERE revogada_em IS NOT NULL AND revogada_em < ?",
                (antes(conexoes_dias),)).rowcount
            r["oauth_clientes"] = db.execute(
                "DELETE FROM oauth_clientes WHERE ativo=0 AND cadastro='automatico' AND aprovado_em IS NULL "
                "AND criado_em < ? AND client_id NOT IN (SELECT client_id FROM oauth_conexoes)",
                (antes(aguardando_dias),)).rowcount
            r["auditoria"] = db.execute("DELETE FROM auditoria WHERE quando < ?", (antes(auditoria_dias),)).rowcount \
                if auditoria_dias > 0 else 0
        return r

    def criar_sessao(self, sessao_hash: str, email: str, expira_em: str) -> None:
        with self._lock_escrita, self._escrita as db:
            db.execute("DELETE FROM sessoes WHERE expira_em < ?", (_agora(),))
            db.execute(
                "INSERT INTO sessoes(id, email, criada_em, expira_em) VALUES (?,?,?,?)",
                (sessao_hash, email, _agora(), expira_em),
            )

    def sessao(self, sessao_hash: str) -> dict | None:
        r = next(iter(self._ler(
            "SELECT u.* FROM sessoes s JOIN usuarios u ON u.email=s.email "
            "WHERE s.id=? AND s.expira_em > ? AND u.ativo=1",
            (sessao_hash, _agora()),
        )), None)
        return self._usuario_dict(r) if r else None

    def encerrar_sessao(self, sessao_hash: str) -> None:
        with self._lock_escrita, self._escrita as db:
            db.execute("DELETE FROM sessoes WHERE id=?", (sessao_hash,))

    def aprendizados_desde(self, autor: str, desde_iso: str) -> int:
        return self._ler(
            "SELECT COUNT(*) FROM documentos WHERE autor=? AND origem IN ('aprendizado','rotina') AND criado_em >= ?",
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

