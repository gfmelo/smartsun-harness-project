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


MODOS_REGISTRO = ("fechado", "aprovacao", "aberto")
# Quem pode usar o MCP: "agentes" = só agentes cadastrados no portal (padrão, v0.5);
# "aberto" = também conexões OAuth de pessoas sem agente e tokens legados (FOTON_TOKENS).
MODOS_MCP = ("agentes", "aberto")


def _modo_mcp(e) -> str:
    modo = (e.get("FOTON_MCP_ACESSO") or "agentes").strip().lower()
    if modo == "bots":  # nome antigo (até a v0.8.2)
        modo = "agentes"
    if modo not in MODOS_MCP:
        raise ValueError(f"FOTON_MCP_ACESSO deve ser um de {', '.join(MODOS_MCP)} (veio '{modo}')")
    return modo


def _modo_registro(e) -> str:
    """FOTON_OAUTH_REGISTRO; sem ela, FOTON_OAUTH_REGISTRO_ABERTO=true (v0.3) vale 'aberto'."""
    modo = (e.get("FOTON_OAUTH_REGISTRO") or "").strip().lower()
    if not modo:
        return "aberto" if _bool(e.get("FOTON_OAUTH_REGISTRO_ABERTO"), False) else "fechado"
    if modo not in MODOS_REGISTRO:
        raise ValueError(f"FOTON_OAUTH_REGISTRO deve ser um de {', '.join(MODOS_REGISTRO)} (veio '{modo}')")
    return modo


@dataclass(frozen=True)
class Agente:
    nome: str
    # Cofres que o agente pode LER. None = todos.
    cofres: frozenset[str] | None = None
    # Onde o agente pode GRAVAR aprendizados: tuplas (cofre, setor|None, atribuicao|None).
    # None = qualquer lugar dos cofres que ele lê.
    escrita: tuple[tuple[str, str | None, str | None], ...] | None = None
    # Para acesso via OAuth: e-mail da pessoa, id da conexão e escopos concedidos.
    dono: str | None = None
    token_id: int | None = None
    escopos: frozenset[str] | None = None  # None = todos (stdio e tokens legados)
    # Agente cadastrado no portal (v0.5): o que ele consome, além do limite por cofre.
    # nos = (cofre, setor|None, atribuicao|None); documentos = ids. None nos dois = sem limite extra.
    nos: tuple[tuple[str, str | None, str | None], ...] | None = None
    documentos: frozenset[int] | None = None
    agente_id: int | None = None

    @classmethod
    def do_acesso(cls, nome: str, acesso: list[dict] | None, **kw) -> "Agente":
        """Agente a partir do acesso de um usuário ([{cofre, setor?, atribuicao?}], None = tudo).
        Regra confirmada pelo Glaucio (13/dez): lê o cofre inteiro, grava só no escopo."""
        if acesso is None:
            return cls(nome, None, None, **kw)
        escopos = tuple((a["cofre"], a.get("setor"), a.get("atribuicao")) for a in acesso)
        return cls(nome, frozenset(e[0] for e in escopos), escopos, **kw)

    @property
    def chave(self) -> str:
        """Identifica o agente no limite de taxa."""
        return f"token:{self.token_id}" if self.token_id is not None else self.nome

    def pode(self, cofre: str | None) -> bool:
        return self.cofres is None or (cofre is not None and cofre in self.cofres)

    @property
    def restrito(self) -> bool:
        """Leitura limitada à seleção de nós e documentos do cadastro do agente."""
        return self.nos is not None or self.documentos is not None

    def pode_ler(self, cofre: str | None, setor: str | None, atribuicao: str | None, documento_id: int) -> bool:
        if not self.pode(cofre):
            return False
        if not self.restrito:
            return True
        if documento_id in (self.documentos or ()):
            return True
        return any(c == cofre and (s is None or s == setor) and (a is None or a == atribuicao)
                   for c, s, a in self.nos or ())

    def pode_gravar(self, cofre: str | None, setor: str | None, atribuicao: str | None) -> bool:
        if not self.pode(cofre):
            return False
        if self.escrita is None:
            return True
        return any(
            c == cofre and (s is None or s == setor) and (a is None or a == atribuicao)
            for c, s, a in self.escrita
        )

    def escopo_texto(self) -> list[str]:
        if self.escrita is None:
            return ["todos os cofres" if self.cofres is None else f"{c} (inteiro)" for c in sorted(self.cofres or [])] \
                if self.cofres is not None else ["todos os cofres"]
        return ["/".join(x for x in e if x) for e in self.escrita]


AGENTE_LOCAL = Agente("local")


def ler_tokens(valor: str | None) -> dict[str, Agente]:
    """FOTON_TOKENS: nome:token[:cofre1|cofre2], separados por vírgula.

    ex.: grok:abc123:administrativo,openbot:def456:administrativo|comercial,admin:xyz
    Sem lista de cofres, o agente acessa todos.
    """
    from .base import normalizar

    tokens: dict[str, Agente] = {}
    for item in _lista(valor):
        partes = item.split(":")
        if len(partes) < 2 or not partes[1].strip():
            continue
        nome, token = partes[0].strip(), partes[1].strip()
        cofres = None
        if len(partes) > 2 and partes[2].strip():
            cofres = frozenset(c for c in (normalizar(x) for x in partes[2].split("|")) if c)
        tokens[token] = Agente(nome, cofres)  # tokens do .env (modo legado): sem restrição de escrita
    return tokens


@dataclass
class Config:
    # Onde fica o banco SQLite (documentos, trechos, vetores e aprendizados).
    banco: Path = Path("dados/foton.db")
    # Modelo de embeddings. "hash" é um embedder offline só para testes.
    # SUPOSIÇÃO: modelo multilingual pequeno, roda em CPU (VPS 4 vCPU / 8 GB).
    modelo_embeddings: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    # Cofre usado quando o documento ou o agente não informa um.
    cofre_padrao: str = "administrativo"
    # Tamanho dos trechos (em caracteres) e sobreposição entre eles.
    tamanho_trecho: int = 1200
    sobreposicao: int = 200
    # Servidor HTTP.
    host: str = "127.0.0.1"
    porta: int = 8000
    # token -> Agente (ver ler_tokens).
    tokens: dict[str, Agente] = field(default_factory=dict)
    # Hosts aceitos no cabeçalho Host (proteção contra DNS rebinding).
    hosts_permitidos: list[str] = field(default_factory=list)
    # SUPOSIÇÃO: aprendizados gravados pelos agentes entram na busca na hora,
    # marcados como "pendente". Com True, só entram depois de aprovados.
    aprendizado_exige_revisao: bool = False
    # Limites por agente (proteção contra agente em loop).
    requisicoes_por_minuto: int = 120
    aprendizados_por_dia: int = 50
    # OAuth (agentes e agentes entram com o login da pessoa, ver oauth.py).
    oauth_access_segundos: int = 600        # access token curto (10 min, como no Brainiac)
    oauth_refresh_dias: int = 30            # refresh com rotação; 0 = sem expiração
    # Registro dinâmico de clientes (RFC 7591):
    #   fechado   = só o admin cadastra (padrão)
    #   aprovacao = o aplicativo se registra sozinho, mas fica parado até um admin aprovar no portal
    #   aberto    = registrou, já pode pedir login (só para teste)
    oauth_registro: str = "fechado"
    # Quem usa o MCP (ver MODOS_MCP). Padrão: só agentes cadastrados no portal.
    mcp_acesso: str = "agentes"
    # Manutenção: tokens vencidos/revogados, pedidos e códigos velhos saem do banco a cada
    # `limpeza_horas`; a auditoria guarda `auditoria_dias` (0 = para sempre).
    limpeza_horas: int = 24
    auditoria_dias: int = 365
    # true = nunca baixa o modelo: usa só o cache (dados/cache/fastembed). Ver DEPLOY.md.
    modelo_offline: bool = False
    # Quantos cálculos de embedding rodam ao mesmo tempo.
    embeddings_simultaneos: int = 2
    # Portal web (pessoas). URL pública mostrada nas telas de conexão, ex.:
    # https://foton.exemplo.com.br (sem ela, usa o endereço da própria requisição).
    url_publica: str = ""
    # Cofres que aparecem como "em breve" antes de terem documentos.
    # SUPOSIÇÃO: comercial e diretoria, conforme o Glaucio citou.
    cofres_previstos: list[str] = field(default_factory=lambda: ["administrativo", "comercial", "diretoria"])
    # Arquivo YAML com cofres > setores > atribuições declarados (ver
    # deploy/estrutura.exemplo.yaml). Opcional.
    estrutura: Path | None = None
    # Empresas licenciadas (v0.10). Contato mostrado na mensagem "Esta empresa não foi licenciada..." e
    # áreas isentas da regra (vendedores nunca são bloqueados). O cadastro fica no banco: foton empresa.
    licenca_contato: str = ""
    empresas_isentos: list[str] = field(default_factory=lambda: ["comercial"])
    # Cookie só por HTTPS (desligue apenas em teste local sem HTTPS).
    cookie_seguro: bool = True

    @property
    def oauth_registro_aberto(self) -> bool:
        """O endpoint /register existe (modos aprovacao e aberto)."""
        return self.oauth_registro in ("aprovacao", "aberto")

    @property
    def url_oauth(self) -> str:
        """Emissor OAuth: a URL pública, ou http://localhost:<porta> em teste local."""
        return (self.url_publica or f"http://localhost:{self.porta}").rstrip("/")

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
            oauth_access_segundos=int(e.get("FOTON_OAUTH_ACCESS_SEGUNDOS", cls.oauth_access_segundos)),
            oauth_refresh_dias=int(e.get("FOTON_OAUTH_REFRESH_DIAS", cls.oauth_refresh_dias)),
            oauth_registro=_modo_registro(e),
            mcp_acesso=_modo_mcp(e),
            limpeza_horas=int(e.get("FOTON_LIMPEZA_HORAS", cls.limpeza_horas)),
            auditoria_dias=int(e.get("FOTON_AUDITORIA_DIAS", cls.auditoria_dias)),
            modelo_offline=_bool(e.get("FOTON_MODELO_OFFLINE"), False),
            url_publica=e.get("FOTON_URL_PUBLICA", ""),
            cofres_previstos=_lista(e.get("FOTON_COFRES_PREVISTOS")) or ["administrativo", "comercial", "diretoria"],
            licenca_contato=e.get("FOTON_LICENCA_CONTATO", ""),
            empresas_isentos=_lista(e.get("FOTON_EMPRESAS_ISENTOS")) if e.get("FOTON_EMPRESAS_ISENTOS") is not None else ["comercial"],
            cookie_seguro=_bool(e.get("FOTON_COOKIE_SEGURO"), True),
            estrutura=Path(e["FOTON_ESTRUTURA"]) if e.get("FOTON_ESTRUTURA") else None,
        )
