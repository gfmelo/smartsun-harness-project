"""Catálogo de bots no banco (v0.5): cadastro, URL de acesso, versões e propostas.

Cada bot é cadastrado por uma pessoa no portal e recebe uma URL secreta
(`/b/<token>`). O banco guarda só o sha256 do token: um vazamento do banco não
dá acesso. A definição do bot (instruções, regras, skills) é versionada; uma
versão nunca muda depois de publicada. Reverter cria uma versão nova com o
conteúdo antigo, para que todas as instalações recebam a correção.

Propostas de melhoria chegam do próprio bot (pela URL ou pelo MCP) ou de uma
pessoa sem papel de admin editando no portal. Aprovar uma proposta com
definição publica uma versão nova na mesma transação.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from datetime import datetime, timezone

PREFIXO_TOKEN = "ftb_"
TIPOS_BOT = ("normal", "admin")
CLIENTES_BOT = ("openbot", "grokbot", "outro")
SITUACOES_BOT = ("ativo", "pausado", "arquivado", "aguardando")  # aguardando: cadastrado por um bot, sem URL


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


class BotsMixin:
    """Métodos de bots da Base. Usa _escrita, _lock_escrita e _ler da Base."""

    def _criar_esquema_bots(self, db: sqlite3.Connection) -> None:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS bots (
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
                ultimo_hash TEXT,                     -- hash que o bot informou ter aplicado
                ultima_situacao TEXT,                 -- ok | erro | modificado
                ultima_mensagem TEXT
            );
            CREATE TABLE IF NOT EXISTS skills_padrao (   -- texto ajustado pelo admin das skills que todo bot recebe
                nome TEXT PRIMARY KEY,
                conteudo TEXT NOT NULL,
                autor TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS bots_dono ON bots(dono);
            CREATE INDEX IF NOT EXISTS bots_oauth ON bots(oauth_client_id);
            CREATE TABLE IF NOT EXISTS bot_versoes (
                id INTEGER PRIMARY KEY,
                bot_id INTEGER NOT NULL REFERENCES bots(id) ON DELETE CASCADE,
                numero INTEGER NOT NULL,
                definicao TEXT NOT NULL,              -- JSON neutro (instruções, regras, skills)
                hash TEXT NOT NULL,
                nota TEXT NOT NULL DEFAULT '',
                autor TEXT NOT NULL,                  -- e-mail, "bot:<chave>" ou "automatico"
                origem TEXT NOT NULL,                 -- cadastro | portal | proposta | reversao
                proposta_id INTEGER,
                criado_em TEXT NOT NULL,
                UNIQUE (bot_id, numero)
            );
            CREATE TABLE IF NOT EXISTS bot_propostas (
                id INTEGER PRIMARY KEY,
                bot_id INTEGER NOT NULL REFERENCES bots(id) ON DELETE CASCADE,
                titulo TEXT NOT NULL,
                descricao TEXT NOT NULL DEFAULT '',
                definicao TEXT,                       -- JSON da definição proposta; NULL = só texto
                base_versao INTEGER NOT NULL,         -- versão vigente quando a proposta chegou
                autor TEXT NOT NULL,
                origem TEXT NOT NULL,                 -- bot | portal
                situacao TEXT NOT NULL DEFAULT 'pendente',  -- pendente | aprovada | rejeitada
                decidido_por TEXT,
                decidido_em TEXT,
                motivo TEXT,
                versao_criada INTEGER,
                criado_em TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS bot_propostas_bot ON bot_propostas(bot_id, situacao);
            """
        )

    # ------------------------------------------------------------- leitura
    @staticmethod
    def _bot_dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["consumo"] = json.loads(d["consumo"] or "[]")
        d["gravacao"] = json.loads(d["gravacao"]) if d.get("gravacao") else None
        d["url_ativa"] = d.pop("token_hash") is not None
        return d

    def bot(self, bot_id: int) -> dict | None:
        r = next(iter(self._ler("SELECT * FROM bots WHERE id=?", (bot_id,))), None)
        return self._bot_dict(r) if r else None

    def bots(self, dono: str | None = None, incluir_arquivados: bool = True) -> list[dict]:
        sql, args = "SELECT * FROM bots WHERE 1=1", []
        if dono:
            sql += " AND dono=?"
            args.append(dono)
        if not incluir_arquivados:
            sql += " AND situacao != 'arquivado'"
        return [self._bot_dict(r) for r in self._ler(sql + " ORDER BY nome", args)]

    def bot_por_token(self, token: str) -> dict | None:
        """Bot ativo dono deste token (o banco só tem o sha256). Dono desativado = nada."""
        if not token or not token.startswith(PREFIXO_TOKEN) or len(token) > 100:
            return None
        r = next(iter(self._ler(
            "SELECT b.* FROM bots b JOIN usuarios u ON u.email=b.dono "
            "WHERE b.token_hash=? AND u.ativo=1", (_sha(token),))), None)
        return self._bot_dict(r) if r else None

    def bot_por_oauth_cliente(self, client_id: str) -> dict | None:
        r = next(iter(self._ler(
            "SELECT * FROM bots WHERE oauth_client_id=? AND situacao='ativo' ORDER BY id LIMIT 1", (client_id,))), None)
        return self._bot_dict(r) if r else None

    def bot_versoes(self, bot_id: int) -> list[dict]:
        return [dict(r) | {"definicao": json.loads(r["definicao"])}
                for r in self._ler("SELECT * FROM bot_versoes WHERE bot_id=? ORDER BY numero DESC", (bot_id,))]

    def bot_versao(self, bot_id: int, numero: int | None = None) -> dict | None:
        if numero is None:
            r = next(iter(self._ler(
                "SELECT v.* FROM bot_versoes v JOIN bots b ON b.id=v.bot_id AND b.versao=v.numero WHERE v.bot_id=?",
                (bot_id,))), None)
        else:
            r = next(iter(self._ler("SELECT * FROM bot_versoes WHERE bot_id=? AND numero=?", (bot_id, numero))), None)
        return dict(r) | {"definicao": json.loads(r["definicao"])} if r else None

    # ------------------------------------------------------------- escrita
    def criar_bot(self, *, chave: str, nome: str, descricao: str, dono: str, tipo: str, cliente: str,
                  consumo: list, gravacao: dict | None, definicao: dict,
                  aguardando: bool = False, autor: str | None = None) -> tuple[int, str | None]:
        """Cria o bot com a versão 1 publicada e devolve (id, token). O token só existe aqui.

        aguardando=True (bot cadastrado por outro bot): sem URL e sem token até um administrador aprovar."""
        token, agora = (None if aguardando else novo_token()), _agora()
        with self._lock_escrita, self._escrita as db:
            if db.execute("SELECT 1 FROM bots WHERE chave=?", (chave,)).fetchone():
                raise ValueError("já existe um bot com este nome")
            cur = db.execute(
                "INSERT INTO bots(chave, nome, descricao, dono, tipo, cliente, consumo, gravacao, situacao, token_hash, "
                "token_prefixo, token_criado_em, versao, criado_em, atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)",
                (chave, nome, descricao, dono, tipo, cliente, json.dumps(consumo, ensure_ascii=False),
                 json.dumps(gravacao, ensure_ascii=False) if gravacao else None,
                 "aguardando" if aguardando else "ativo", _sha(token) if token else None,
                 token[:10] if token else None, agora if token else None, agora, agora),
            )
            bot_id = cur.lastrowid
            db.execute(
                "INSERT INTO bot_versoes(bot_id, numero, definicao, hash, nota, autor, origem, criado_em) "
                "VALUES (?,1,?,?,?,?,'cadastro',?)",
                (bot_id, json.dumps(definicao, ensure_ascii=False), hash_json(definicao),
                 "Cadastro por bot" if aguardando else "Cadastro", autor or dono, agora),
            )
        return bot_id, token

    CAMPOS_EDITAVEIS = ("nome", "descricao", "tipo", "cliente", "consumo", "gravacao", "situacao", "oauth_client_id")

    def atualizar_bot(self, bot_id: int, **campos) -> bool:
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
            cur = db.execute(f"UPDATE bots SET {', '.join(sets)}, atualizado_em=? WHERE id=?", (*args, _agora(), bot_id))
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

    def contar_bots_aguardando(self, dono: str) -> int:
        return next(iter(self._ler("SELECT COUNT(*) AS n FROM bots WHERE dono=? AND situacao='aguardando'", (dono,))))["n"]

    def aprovar_bot_aguardando(self, bot_id: int) -> str | None:
        """Ativa um bot que um bot cadastrou e gera a URL dele. None se não estiver aguardando."""
        token = novo_token()
        with self._lock_escrita, self._escrita as db:
            cur = db.execute("UPDATE bots SET situacao='ativo', token_hash=?, token_prefixo=?, token_criado_em=?, "
                             "atualizado_em=? WHERE id=? AND situacao='aguardando'",
                             (_sha(token), token[:10], _agora(), _agora(), bot_id))
        return token if cur.rowcount else None

    def trocar_token_bot(self, bot_id: int) -> str | None:
        """Gera uma URL nova; a anterior para de funcionar na hora."""
        token = novo_token()
        with self._lock_escrita, self._escrita as db:
            cur = db.execute("UPDATE bots SET token_hash=?, token_prefixo=?, token_criado_em=? WHERE id=?",
                             (_sha(token), token[:10], _agora(), bot_id))
        return token if cur.rowcount else None

    def revogar_token_bot(self, bot_id: int) -> bool:
        with self._lock_escrita, self._escrita as db:
            cur = db.execute("UPDATE bots SET token_hash=NULL, token_prefixo=NULL WHERE id=?", (bot_id,))
            return cur.rowcount > 0

    def _publicar(self, db, bot_id: int, definicao: dict, autor: str, origem: str, nota: str,
                  proposta_id: int | None = None) -> int:
        atual = db.execute("SELECT versao FROM bots WHERE id=?", (bot_id,)).fetchone()
        if not atual:
            raise ValueError("bot não encontrado")
        numero, agora = atual[0] + 1, _agora()
        db.execute(
            "INSERT INTO bot_versoes(bot_id, numero, definicao, hash, nota, autor, origem, proposta_id, criado_em) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (bot_id, numero, json.dumps(definicao, ensure_ascii=False), hash_json(definicao), nota[:500], autor,
             origem, proposta_id, agora),
        )
        db.execute("UPDATE bots SET versao=?, atualizado_em=? WHERE id=?", (numero, agora, bot_id))
        return numero

    def publicar_versao_bot(self, bot_id: int, definicao: dict, autor: str, origem: str = "portal",
                            nota: str = "") -> int:
        with self._lock_escrita, self._escrita as db:
            return self._publicar(db, bot_id, definicao, autor, origem, nota)

    def reverter_bot(self, bot_id: int, numero: int, autor: str) -> int:
        """Nova versão com o conteúdo da versão `numero` (o histórico só cresce)."""
        with self._lock_escrita, self._escrita as db:
            r = db.execute("SELECT definicao FROM bot_versoes WHERE bot_id=? AND numero=?", (bot_id, numero)).fetchone()
            if not r:
                raise ValueError("versão não encontrada")
            return self._publicar(db, bot_id, json.loads(r[0]), autor, "reversao", f"Reversão para a versão {numero}")

    def registrar_estado_bot(self, bot_id: int, *, hash_: str | None = None, situacao: str | None = None,
                             mensagem: str | None = None) -> None:
        """Último contato do bot; com hash/situação, o que ele informou ter aplicado."""
        with self._lock_escrita, self._escrita as db:
            if situacao is None:
                db.execute("UPDATE bots SET ultimo_acesso=? WHERE id=?", (_agora(), bot_id))
            else:
                db.execute(
                    "UPDATE bots SET ultimo_acesso=?, ultimo_hash=?, ultima_situacao=?, ultima_mensagem=? WHERE id=?",
                    (_agora(), hash_, situacao, (mensagem or "")[:500] or None, bot_id),
                )

    # ------------------------------------------------------------- propostas
    @staticmethod
    def _proposta_dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["definicao"] = json.loads(d["definicao"]) if d.get("definicao") else None
        return d

    def criar_proposta_bot(self, bot_id: int, *, titulo: str, descricao: str, definicao: dict | None,
                           autor: str, origem: str) -> int:
        with self._lock_escrita, self._escrita as db:
            versao = db.execute("SELECT versao FROM bots WHERE id=?", (bot_id,)).fetchone()
            if not versao:
                raise ValueError("bot não encontrado")
            cur = db.execute(
                "INSERT INTO bot_propostas(bot_id, titulo, descricao, definicao, base_versao, autor, origem, criado_em) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (bot_id, titulo, descricao, json.dumps(definicao, ensure_ascii=False) if definicao is not None else None,
                 versao[0], autor, origem, _agora()),
            )
            return cur.lastrowid

    def proposta_bot(self, proposta_id: int) -> dict | None:
        r = next(iter(self._ler("SELECT * FROM bot_propostas WHERE id=?", (proposta_id,))), None)
        return self._proposta_dict(r) if r else None

    def propostas_bot(self, *, bot_id: int | None = None, donos: str | None = None, situacao: str | None = None,
                      limite: int = 200) -> list[dict]:
        sql = ("SELECT p.*, b.nome AS bot_nome, b.chave AS bot_chave, b.dono AS bot_dono, b.versao AS versao_atual "
               "FROM bot_propostas p JOIN bots b ON b.id=p.bot_id WHERE 1=1")
        args: list = []
        if bot_id is not None:
            sql += " AND p.bot_id=?"
            args.append(bot_id)
        if donos:
            sql += " AND b.dono=?"
            args.append(donos)
        if situacao:
            sql += " AND p.situacao=?"
            args.append(situacao)
        sql += " ORDER BY p.id DESC LIMIT ?"
        args.append(max(1, min(limite, 1000)))
        return [self._proposta_dict(r) for r in self._ler(sql, args)]

    def contar_propostas_bot(self, bot_id: int, *, situacao: str | None = None, desde: str | None = None) -> int:
        sql, args = "SELECT COUNT(*) FROM bot_propostas WHERE bot_id=?", [bot_id]
        if situacao:
            sql += " AND situacao=?"
            args.append(situacao)
        if desde:
            sql += " AND criado_em>=?"
            args.append(desde)
        return self._ler(sql, args)[0][0]

    def decidir_proposta_bot(self, proposta_id: int, *, aprovar: bool, ator: str, motivo: str = "") -> dict:
        """Aprova (publicando a definição proposta, se houver) ou rejeita. Só propostas pendentes."""
        with self._lock_escrita, self._escrita as db:
            r = db.execute("SELECT * FROM bot_propostas WHERE id=?", (proposta_id,)).fetchone()
            if not r or r["situacao"] != "pendente":
                raise ValueError("proposta não encontrada ou já decidida")
            versao = None
            if aprovar and r["definicao"]:
                versao = self._publicar(db, r["bot_id"], json.loads(r["definicao"]), ator, "proposta",
                                        r["titulo"], proposta_id)
            db.execute(
                "UPDATE bot_propostas SET situacao=?, decidido_por=?, decidido_em=?, motivo=?, versao_criada=? WHERE id=?",
                ("aprovada" if aprovar else "rejeitada", ator, _agora(), motivo[:500] or None, versao, proposta_id),
            )
        return {"situacao": "aprovada" if aprovar else "rejeitada", "versao": versao}
