"""Permissões por usuário (v0.9): uma flag por área do portal.

No portal, "agente" é o nome visível do que o código chama de agente (rotas, campos e chaves seguem agente/agentes).

O administrador tem todas, sempre. Para os membros, a lista fica em `usuarios.permissoes` (JSON);
NULL quer dizer "padrão de membro" (PADRAO_MEMBRO), o que leva os usuários antigos para o formato
novo sem migrar dados e já fecha a criação de agentes por quem não é administrador.
"""
from __future__ import annotations

# chave -> (rótulo, o que libera). A ordem é a da tela do portal.
PERMISSOES: dict[str, tuple[str, str]] = {
    "mapa": ("Mapa e busca", "Ver o mapa, abrir documentos e buscar na base (dentro dos cofres liberados)."),
    "documentacao": ("SKILL.md e documentação", "Ver e copiar a SKILL.md e a página de como conectar."),
    "conexoes": ("Conexões OAuth", "Autorizar aplicativos por login OAuth (ex.: Claude Code) e gerenciar Minhas conexões."),
    "agentes_ver": ("Ver agentes", "Ver os próprios agentes, as versões e as propostas deles."),
    "agentes_editar": ("Editar agentes", "Editar o cadastro dos próprios agentes, propor mudanças e trocar ou revogar a URL."),
    "agentes_criar": ("Criar agentes", "Cadastrar agentes novos."),
    "agentes_aprovar": ("Aprovar propostas de agentes",
                     "Ver todos os agentes, aprovar ou rejeitar propostas e cadastros feitos por agentes e reverter versões."),
    "revisao": ("Revisar rotinas e aprendizados",
                "Aprovar ou rejeitar o que os agentes propuseram, só nos cofres, setores e atribuições da pessoa."),
    "usuarios": ("Usuários", "Criar e editar usuários (sem promover a administrador nem dar mais do que tem)."),
    "aplicativos": ("Aplicativos e conexões", "Aplicativos OAuth e conexões de todas as pessoas."),
    "auditoria": ("Auditoria", "Ver o registro de auditoria."),
    "skills_padrao": ("Skills padrão", "Ajustar o texto das skills que todo agente recebe."),
}

TODAS = tuple(PERMISSOES)

# O que um membro tem quando ninguém escolheu outra coisa: o mesmo que tinha até a v0.8.2,
# menos criar agentes (só administradores criam, decisão do Glaucio em 16/dez/2026).
PADRAO_MEMBRO = ("mapa", "documentacao", "conexoes", "agentes_ver", "agentes_editar")

# Quem tem uma destas precisa enxergar a lista de agentes para usá-la.
_IMPLICA = {"agentes_editar": ("agentes_ver",), "agentes_criar": ("agentes_ver",), "agentes_aprovar": ("agentes_ver",)}


def normalizar(valor) -> list[str] | None:
    """Lista de chaves válidas, sem repetição, na ordem de PERMISSOES. None = padrão de membro."""
    if valor is None:
        return None
    if not isinstance(valor, (list, tuple, set, frozenset)) or not all(isinstance(p, str) for p in valor):
        raise ValueError("permissões: envie uma lista de nomes")
    desconhecidas = sorted(set(valor) - set(PERMISSOES))
    if desconhecidas:
        raise ValueError(f"permissão desconhecida: {', '.join(desconhecidas)}")
    conjunto = set(valor)
    for p in list(conjunto):
        conjunto.update(_IMPLICA.get(p, ()))
    return [p for p in TODAS if p in conjunto]


def efetivas(usuario: dict | None) -> frozenset[str]:
    """O que a pessoa pode de fato: admin tudo; desativado nada; membro a lista salva ou o padrão."""
    if not usuario or usuario.get("ativo") is False:
        return frozenset()
    if usuario.get("papel") == "admin":
        return frozenset(TODAS)
    salvas = usuario.get("permissoes")
    return frozenset(normalizar(PADRAO_MEMBRO if salvas is None else salvas) or ())


def tem(usuario: dict | None, *perms: str) -> bool:
    """True se a pessoa tem TODAS as permissões pedidas."""
    ef = efetivas(usuario)
    return all(p in ef for p in perms)


def catalogo() -> list[dict]:
    """Para a tela do portal: chave, rótulo, descrição e se vem marcada para membros."""
    return [{"chave": k, "nome": n, "descricao": d, "padrao_membro": k in PADRAO_MEMBRO}
            for k, (n, d) in PERMISSOES.items()]
