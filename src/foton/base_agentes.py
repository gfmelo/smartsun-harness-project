"""Catálogo de agentes no banco (v0.5): cadastro, URL de acesso, versões e propostas.

Cada agente é cadastrado por uma pessoa no portal e recebe uma URL secreta
(`/a/<token>`). O banco guarda só o sha256 do token: um vazamento do banco não
dá acesso. A definição do agente (instruções, regras, skills) é versionada; uma
versão nunca muda depois de publicada. Reverter cria uma versão nova com o
conteúdo antigo, para que todas as instalações recebam a correção.

Propostas de melhoria chegam do próprio agente (pela URL ou pelo MCP) ou de uma
pessoa sem papel de admin editando no portal. Aprovar uma proposta com
definição publica uma versão nova na mesma transação.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from datetime import datetime, timezone

PREFIXO_TOKEN = "ftag_"
TIPOS_AGENTE = ("normal", "admin")
CLIENTES_AGENTE = ("openbot", "grokbot", "outro")
SITUACOES_AGENTE = ("ativo", "pausado", "arquivado", "aguardando")  # aguardando: cadastrado por um agente, sem URL


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


def hash_json(obj) -> str:
    """sha256 do JSON canônico (chaves ordenadas, sem espaços)."""
    texto = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def novo_token() -> str:
    return PREFIXO_TOKEN + secrets.token_urlsafe(32)  # 256 bits


class AgentesMixin:
    """Métodos de agentes da Base. Usa _escrita, _lock_escrita e _ler da Base."""

    @staticmethod
    def _migrar_bots_para_agentes(db: sqlite3.Connection) -> None:
        """v0.9: o que se chamava bot passa a se chamar agente também no banco. Renomeia tabelas, colunas,
        índices, a skill padrão e as permissões salvas. Os tokens antigos (ftb_) deixam de valer:
        decisão do Glaucio (16/dez/2026), as URLs são geradas de novo no portal."""
        tabelas = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "bots" not in tabelas or "agentes" in tabelas:
            return
        for idx in ("bots_dono", "bots_oauth", "bot_propostas_bot"):
            db.execute(f"DROP INDEX IF EXISTS {idx}")
        db.execute("ALTER TABLE bots RENAME TO agentes")
        for velha, nova in (("bot_versoes", "agente_versoes"), ("bot_propostas", "agente_propostas")):
            if velha in tabelas:
                db.execute(f"ALTER TABLE {velha} RENAME TO {nova}")
                db.execute(f"ALTER TABLE {nova} RENAME COLUMN bot_id TO agente_id")
        # URLs antigas param de valer: o token guardado é de um prefixo que não existe mais
        db.execute("UPDATE agentes SET token_hash=NULL, token_prefixo=NULL WHERE token_hash IS NOT NULL")
        if "skills_padrao" in tabelas:
            db.execute("UPDATE skills_padrao SET nome='criar-agente' WHERE nome='criar-bot'")
        cols = {r[1] for r in db.execute("PRAGMA table_info(usuarios)")}
        if "permissoes" in cols:
            for email, bruto in db.execute("SELECT email, permissoes FROM usuarios WHERE permissoes IS NOT NULL").fetchall():
                db.execute("UPDATE usuarios SET permissoes=? WHERE email=?",
                           (bruto.replace('"bots_', '"agentes_'), email))

    def _criar_esquema_agentes(self, db: sqlite3.Connection) -> None:
        self._migrar_bots_para_agentes(db)
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS agentes (
                id INTEGER PRIMARY KEY,
                chave TEXT NOT NULL UNIQUE,           -- ex.: contas-a-pagar-renata
                nome TEXT NOT NULL,
                descricao TEXT NOT NULL DEFAULT '',
                dono TEXT NOT NULL,                   -- e-mail de quem cadastrou
                tipo TEXT NOT NULL DEFAULT 'normal',  -- normal | admin (propostas aprovadas sozinhas)
                cliente TEXT NOT NULL DEFAULT 'openbot',  -- openbot | grokbot | outro
                consumo TEXT NOT NULL DEFAULT '[]',   -- JSON: [{cofre, setor?, atribuicao?} | {documento}]
                gravacao TEXT,                        -- JSON {cofre, setor, atribuicao?}; NULL = não grava
                situacao TEXT NOT NULL DEFAULT 'ativo',   -- ativo | pausado | arquivado | aguardando
                token_hash TEXT UNIQUE,               -- sha256 do token da URL; NULL = URL revogada
                token_prefixo TEXT,                   -- começo do token, só para reconhecer
                token_criado_em TEXT,
                oauth_client_id TEXT,                 -- aplicativo OAuth vinculado (opcional)
                versao INTEGER NOT NULL DEFAULT 0,    -- número da versão publicada
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL,
                ultimo_acesso TEXT,
                ultimo_hash TEXT,                     -- hash que o agente informou ter aplicado
                ultima_situacao TEXT,                 -- ok | erro | modificado
                ultima_mensagem TEXT
            );
            CREATE TABLE IF NOT EXISTS skills_padrao (   -- texto ajustado pelo admin das skills que todo agente recebe
                nome TEXT PRIMARY KEY,
                conteudo TEXT NOT NULL,
                autor TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS agentes_dono ON agentes(dono);
            CREATE INDEX IF NOT EXISTS agentes_oauth ON agentes(oauth_client_id);
            CREATE TABLE IF NOT EXISTS agente_versoes (
                id INTEGER PRIMARY KEY,
                agente_id INTEGER NOT NULL REFERENCES agentes(id) ON DELETE CASCADE,
                numero INTEGER NOT NULL,
                definicao TEXT NOT NULL,              -- JSON neutro (instruções, regras, skills)
                hash TEXT NOT NULL,
                nota TEXT NOT NULL DEFAULT '',
                autor TEXT NOT NULL,                  -- e-mail, "agente:<chave>" ou "automatico"
                origem TEXT NOT NULL,                 -- cadastro | portal | proposta | reversao
                proposta_id INTEGER,
                criado_em TEXT NOT NULL,
                UNIQUE (agente_id, numero)
            );
            CREATE TABLE IF NOT EXISTS agente_propostas (
                id INTEGER PRIMARY KEY,
                agente_id INTEGER NOT NULL REFERENCES agentes(id) ON DELETE CASCADE,
                titulo TEXT NOT NULL,
                descricao TEXT NOT NULL DEFAULT '',
                definicao TEXT,                       -- JSON da definição proposta; NULL = só texto
                base_versao INTEGER NOT NULL,         -- versão vigente quando a proposta chegou
                autor TEXT NOT NULL,
                origem TEXT NOT NULL,                 -- agente | portal
                situacao TEXT NOT NULL DEFAULT 'pendente',  -- pendente | aprovada | rejeitada
                decidido_por TEXT,
                decidido_em TEXT,
                motivo TEXT,
                versao_criada INTEGER,
                criado_em TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS agente_propostas_agente ON agente_propostas(agente_id, situacao);
            """
        )

    # ------------------------------------------------------------- leitura
    @staticmethod
    def _agente_dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["consumo"] = json.loads(d["consumo"] or "[]")
        d["gravacao"] = json.loads(d["gravacao"]) if d.get("gravacao") else None
        d["url_ativa"] = d.pop("token_hash") is not None
        return d

    def agente(self, agente_id: int) -> dict | None:
        r = next(iter(self._ler("SELECT * FROM agentes WHERE id=?", (agente_id,))), None)
        return self._agente_dict(r) if r else None

    def agentes(self, dono: str | None = None, incluir_arquivados: bool = True) -> list[dict]:
        sql, args = "SELECT * FROM agentes WHERE 1=1", []
        if dono:
            sql += " AND dono=?"
            args.append(dono)
        if not incluir_arquivados:
            sql += " AND situacao != 'arquivado'"
        return [self._agente_dict(r) for r in self._ler(sql + " ORDER BY nome", args)]

    def agente_por_token(self, token: str) -> dict | None:
        """Agente ativo dono deste token (o banco só tem o sha256). Dono desativado = nada."""
        if not token or not token.startswith(PREFIXO_TOKEN) or len(token) > 100:
            return None
        r = next(iter(self._ler(
            "SELECT b.* FROM agentes b JOIN usuarios u ON u.email=b.dono "
            "WHERE b.token_hash=? AND u.ativo=1", (_sha(token),))), None)
        return self._agente_dict(r) if r else None

    def agente_por_oauth_cliente(self, client_id: str) -> dict | None:
        r = next(iter(self._ler(
            "SELECT * FROM agentes WHERE oauth_client_id=? AND situacao='ativo' ORDER BY id LIMIT 1", (client_id,))), None)
        return self._agente_dict(r) if r else None

    def agente_versoes(self, agente_id: int) -> list[dict]:
        return [dict(r) | {"definicao": json.loads(r["definicao"])}
                for r in self._ler("SELECT * FROM agente_versoes WHERE agente_id=? ORDER BY numero DESC", (agente_id,))]

    def agente_versao(self, agente_id: int, numero: int | None = None) -> dict | None:
        if numero is None:
            r = next(iter(self._ler(
                "SELECT v.* FROM agente_versoes v JOIN agentes b ON b.id=v.agente_id AND b.versao=v.numero WHERE v.agente_id=?",
                (agente_id,))), None)
        else:
            r = next(iter(self._ler("SELECT * FROM agente_versoes WHERE agente_id=? AND numero=?", (agente_id, numero))), None)
        return dict(r) | {"definicao": json.loads(r["definicao"])} if r else None

    # ------------------------------------------------------------- escrita
    def criar_agente(self, *, chave: str, nome: str, descricao: str, dono: str, tipo: str, cliente: str,
                  consumo: list, gravacao: dict | None, definicao: dict,
                  aguardando: bool = False, autor: str | None = None) -> tuple[int, str | None]:
        """Cria o agente com a versão 1 publicada e devolve (id, token). O token só existe aqui.

        aguardando=True (agente cadastrado por outro agente): sem URL e sem token até um administrador aprovar."""
        token, agora = (None if aguardando else novo_token()), _agora()
        with self._lock_escrita, self._escrita as db:
            if db.execute("SELECT 1 FROM agentes WHERE chave=?", (chave,)).fetchone():
                raise ValueError("já existe um agente com este nome")
            cur = db.execute(
                "INSERT INTO agentes(chave, nome, descricao, dono, tipo, cliente, consumo, gravacao, situacao, token_hash, "
                "token_prefixo, token_criado_em, versao, criado_em, atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)",
                (chave, nome, descricao, dono, tipo, cliente, json.dumps(consumo, ensure_ascii=False),
                 json.dumps(gravacao, ensure_ascii=False) if gravacao else None,
                 "aguardando" if aguardando else "ativo", _sha(token) if token else None,
                 token[:10] if token else None, agora if token else None, agora, agora),
            )
            agente_id = cur.lastrowid
            db.execute(
                "INSERT INTO agente_versoes(agente_id, numero, definicao, hash, nota, autor, origem, criado_em) "
                "VALUES (?,1,?,?,?,?,'cadastro',?)",
                (agente_id, json.dumps(definicao, ensure_ascii=False), hash_json(definicao),
                 "Cadastro por agente" if aguardando else "Cadastro", autor or dono, agora),
            )
        return agente_id, token

    CAMPOS_EDITAVEIS = ("nome", "descricao", "tipo", "cliente", "consumo", "gravacao", "situacao", "oauth_client_id")

    def atualizar_agente(self, agente_id: int, **campos) -> bool:
        sets, args = [], []
        for k, v in campos.items():
            if k not in self.CAMPOS_EDITAVEIS:
                raise ValueError(f"campo não editável: {k}")
            if k in ("consumo", "gravacao") and v is not None:
                v = json.dumps(v, ensure_ascii=False)
            sets.append(f"{k}=?")
            args.append(v)
        if not sets:
            return False
        with self._lock_escrita, self._escrita as db:
            cur = db.execute(f"UPDATE agentes SET {', '.join(sets)}, atualizado_em=? WHERE id=?", (*args, _agora(), agente_id))
            return cur.rowcount > 0

    def skills_padrao_editadas(self) -> dict[str, dict]:
        return {r["nome"]: dict(r) for r in self._ler("SELECT * FROM skills_padrao")}

    def salvar_skill_padrao(self, nome: str, conteudo: str, autor: str) -> None:
        with self._lock_escrita, self._escrita as db:
            db.execute("INSERT INTO skills_padrao(nome, conteudo, autor, atualizado_em) VALUES (?,?,?,?) "
                       "ON CONFLICT(nome) DO UPDATE SET conteudo=excluded.conteudo, autor=excluded.autor, "
                       "atualizado_em=excluded.atualizado_em", (nome, conteudo, autor, _agora()))

    def restaurar_skill_padrao(self, nome: str) -> bool:
        with self._lock_escrita, self._escrita as db:
            return db.execute("DELETE FROM skills_padrao WHERE nome=?", (nome,)).rowcount > 0

    def contar_agentes_aguardando(self, dono: str) -> int:
        return next(iter(self._ler("SELECT COUNT(*) AS n FROM agentes WHERE dono=? AND situacao='aguardando'", (dono,))))["n"]

    def aprovar_agente_aguardando(self, agente_id: int) -> str | None:
        """Ativa um agente que um agente cadastrou e gera a URL dele. None se não estiver aguardando."""
        token = novo_token()
        with self._lock_escrita, self._escrita as db:
            cur = db.execute("UPDATE agentes SET situacao='ativo', token_hash=?, token_prefixo=?, token_criado_em=?, "
                             "atualizado_em=? WHERE id=? AND situacao='aguardando'",
                             (_sha(token), token[:10], _agora(), _agora(), agente_id))
        return token if cur.rowcount else None

    def trocar_token_agente(self, agente_id: int) -> str | None:
        """Gera uma URL nova; a anterior para de funcionar na hora."""
        token = novo_token()
        with self._lock_escrita, self._escrita as db:
            cur = db.execute("UPDATE agentes SET token_hash=?, token_prefixo=?, token_criado_em=? WHERE id=?",
                             (_sha(token), token[:10], _agora(), agente_id))
        return token if cur.rowcount else None

    def revogar_token_agente(self, agente_id: int) -> bool:
        with self._lock_escrita, self._escrita as db:
            cur = db.execute("UPDATE agentes SET token_hash=NULL, token_prefixo=NULL WHERE id=?", (agente_id,))
            return cur.rowcount > 0

    def _publicar(self, db, agente_id: int, definicao: dict, autor: str, origem: str, nota: str,
                  proposta_id: int | None = None) -> int:
        atual = db.execute("SELECT versao FROM agentes WHERE id=?", (agente_id,)).fetchone()
        if not atual:
            raise ValueError("agente não encontrado")
        numero, agora = atual[0] + 1, _agora()
        db.execute(
            "INSERT INTO agente_versoes(agente_id, numero, definicao, hash, nota, autor, origem, proposta_id, criado_em) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (agente_id, numero, json.dumps(definicao, ensure_ascii=False), hash_json(definicao), nota[:500], autor,
             origem, proposta_id, agora),
        )
        db.execute("UPDATE agentes SET versao=?, atualizado_em=? WHERE id=?", (numero, agora, agente_id))
        return numero

    def publicar_versao_agente(self, agente_id: int, definicao: dict, autor: str, origem: str = "portal",
                            nota: str = "") -> int:
        with self._lock_escrita, self._escrita as db:
            return self._publicar(db, agente_id, definicao, autor, origem, nota)

    def reverter_agente(self, agente_id: int, numero: int, autor: str) -> int:
        """Nova versão com o conteúdo da versão `numero` (o histórico só cresce)."""
        with self._lock_escrita, self._escrita as db:
            r = db.execute("SELECT definicao FROM agente_versoes WHERE agente_id=? AND numero=?", (agente_id, numero)).fetchone()
            if not r:
                raise ValueError("versão não encontrada")
            return self._publicar(db, agente_id, json.loads(r[0]), autor, "reversao", f"Reversão para a versão {numero}")

    def registrar_estado_agente(self, agente_id: int, *, hash_: str | None = None, situacao: str | None = None,
                             mensagem: str | None = None) -> None:
        """Último contato do agente; com hash/situação, o que ele informou ter aplicado."""
        with self._lock_escrita, self._escrita as db:
            if situacao is None:
                db.execute("UPDATE agentes SET ultimo_acesso=? WHERE id=?", (_agora(), agente_id))
            else:
                db.execute(
                    "UPDATE agentes SET ultimo_acesso=?, ultimo_hash=?, ultima_situacao=?, ultima_mensagem=? WHERE id=?",
                    (_agora(), hash_, situacao, (mensagem or "")[:500] or None, agente_id),
                )

    # ------------------------------------------------------------- propostas
    @staticmethod
    def _proposta_dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["definicao"] = json.loads(d["definicao"]) if d.get("definicao") else None
        return d

    def criar_proposta_agente(self, agente_id: int, *, titulo: str, descricao: str, definicao: dict | None,
                           autor: str, origem: str) -> int:
        with self._lock_escrita, self._escrita as db:
            versao = db.execute("SELECT versao FROM agentes WHERE id=?", (agente_id,)).fetchone()
            if not versao:
                raise ValueError("agente não encontrado")
            cur = db.execute(
                "INSERT INTO agente_propostas(agente_id, titulo, descricao, definicao, base_versao, autor, origem, criado_em) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (agente_id, titulo, descricao, json.dumps(definicao, ensure_ascii=False) if definicao is not None else None,
                 versao[0], autor, origem, _agora()),
            )
            return cur.lastrowid

    def proposta_agente(self, proposta_id: int) -> dict | None:
        r = next(iter(self._ler("SELECT * FROM agente_propostas WHERE id=?", (proposta_id,))), None)
        return self._proposta_dict(r) if r else None

    def propostas_agente(self, *, agente_id: int | None = None, donos: str | None = None, situacao: str | None = None,
                      limite: int = 200) -> list[dict]:
        sql = ("SELECT p.*, b.nome AS agente_nome, b.chave AS agente_chave, b.dono AS agente_dono, b.versao AS versao_atual "
               "FROM agente_propostas p JOIN agentes b ON b.id=p.agente_id WHERE 1=1")
        args: list = []
        if agente_id is not None:
            sql += " AND p.agente_id=?"
            args.append(agente_id)
        if donos:
            sql += " AND b.dono=?"
            args.append(donos)
        if situacao:
            sql += " AND p.situacao=?"
            args.append(situacao)
        sql += " ORDER BY p.id DESC LIMIT ?"
        args.append(max(1, min(limite, 1000)))
        return [self._proposta_dict(r) for r in self._ler(sql, args)]

    def contar_propostas_agente(self, agente_id: int, *, situacao: str | None = None, desde: str | None = None) -> int:
        sql, args = "SELECT COUNT(*) FROM agente_propostas WHERE agente_id=?", [agente_id]
        if situacao:
            sql += " AND situacao=?"
            args.append(situacao)
        if desde:
            sql += " AND criado_em>=?"
            args.append(desde)
        return self._ler(sql, args)[0][0]

    def decidir_proposta_agente(self, proposta_id: int, *, aprovar: bool, ator: str, motivo: str = "") -> dict:
        """Aprova (publicando a definição proposta, se houver) ou rejeita. Só propostas pendentes."""
        with self._lock_escrita, self._escrita as db:
            r = db.execute("SELECT * FROM agente_propostas WHERE id=?", (proposta_id,)).fetchone()
            if not r or r["situacao"] != "pendente":
                raise ValueError("proposta não encontrada ou já decidida")
            versao = None
            if aprovar and r["definicao"]:
                versao = self._publicar(db, r["agente_id"], json.loads(r["definicao"]), ator, "proposta",
                                        r["titulo"], proposta_id)
            db.execute(
                "UPDATE agente_propostas SET situacao=?, decidido_por=?, decidido_em=?, motivo=?, versao_criada=? WHERE id=?",
                ("aprovada" if aprovar else "rejeitada", ator, _agora(), motivo[:500] or None, versao, proposta_id),
            )
        return {"situacao": "aprovada" if aprovar else "rejeitada", "versao": versao}
