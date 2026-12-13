"""Linha de comando: foton <comando>."""

from __future__ import annotations

import argparse
import json
import logging
import secrets
import sys
from pathlib import Path

from .base import STATUS_APROVADO, STATUS_PENDENTE, STATUS_REJEITADO, Base
from .config import Config
from .embeddings import criar_embedder


def _base(config: Config) -> Base:
    return Base(
        config.banco, criar_embedder(config.modelo_embeddings), max_embeddings_simultaneos=config.embeddings_simultaneos
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="foton", description="Fóton: base de conhecimento MCP da SmartSun")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("servir", help="sobe o servidor MCP")
    s.add_argument("--stdio", action="store_true", help="usa stdio (cliente local) em vez de HTTP")

    s = sub.add_parser("ingerir", help="indexa uma pasta de documentos")
    s.add_argument("pasta", type=Path)
    s.add_argument("--manter-ausentes", action="store_true", help="não remove da base arquivos que sumiram")

    s = sub.add_parser("buscar", help="testa uma busca pela linha de comando")
    s.add_argument("pergunta")
    s.add_argument("--cofre")
    s.add_argument("--setor")
    s.add_argument("--atribuicao")
    s.add_argument("--limite", type=int, default=5)

    sub.add_parser("estrutura", help="mostra a árvore cofre > setor > atribuição")

    s = sub.add_parser("listar", help="lista documentos")
    s.add_argument("--cofre")
    s.add_argument("--origem", choices=["documento", "aprendizado"])
    s.add_argument("--status", choices=[STATUS_APROVADO, STATUS_PENDENTE, STATUS_REJEITADO])

    s = sub.add_parser("ver", help="mostra um documento")
    s.add_argument("id", type=int)
    for nome in ("aprovar", "rejeitar"):
        s = sub.add_parser(nome, help=f"{nome} um aprendizado gravado por bot")
        s.add_argument("id", type=int)

    sub.add_parser("gerar-token", help="gera um token aleatório para um bot")

    u = sub.add_parser("usuario", help="contas de pessoas no portal web")
    us = u.add_subparsers(dest="acao", required=True)
    s = us.add_parser("criar", help="cria ou atualiza (troca a senha e encerra as sessões)")
    s.add_argument("email")
    s.add_argument("--nome", required=True)
    s.add_argument("--cofres", help="lista separada por vírgula; sem ela, acessa todos")
    s.add_argument("--acesso", help="escopos separados por vírgula: cofre, cofre/setor ou cofre/setor/atribuicao")
    s.add_argument("--admin", action="store_true", help="papel admin (gerencia usuários e vê tudo)")
    s = us.add_parser("editar", help="muda nome, papel ou acesso sem trocar a senha")
    s.add_argument("email")
    s.add_argument("--nome")
    s.add_argument("--papel", choices=["admin", "membro"])
    s.add_argument("--acesso", help='escopos separados por vírgula; "todos" libera tudo')
    us.add_parser("listar")
    s = us.add_parser("desativar", help="bloqueia a conta, encerra as sessões e invalida as conexões OAuth")
    s.add_argument("email")

    c = sub.add_parser("cliente", help="clientes OAuth (aplicativos/bots que podem pedir login)")
    cs = c.add_subparsers(dest="acao", required=True)
    s = cs.add_parser("criar", help="cadastra ou atualiza um cliente público (PKCE, sem segredo)")
    s.add_argument("client_id")
    s.add_argument("--nome", required=True)
    s.add_argument("--redirect", action="append", required=True, help="URI de retorno exata (repita para várias)")
    cs.add_parser("listar")
    s = cs.add_parser("desativar", help="desativa e revoga todas as conexões do cliente")
    s.add_argument("client_id")

    k = sub.add_parser("conexao", help="conexões OAuth autorizadas pelas pessoas")
    ks = k.add_subparsers(dest="acao", required=True)
    s = ks.add_parser("listar")
    s.add_argument("email", nargs="?")
    s = ks.add_parser("revogar")
    s.add_argument("id", type=int)

    s = sub.add_parser("auditoria", help="últimas ações registradas")
    s.add_argument("--limite", type=int, default=50)

    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = Config.do_ambiente()

    if a.cmd == "gerar-token":
        print(secrets.token_urlsafe(32))
        return 0

    base = _base(config)
    if a.cmd == "servir":
        if a.stdio:
            from .servidor import criar_servidor

            criar_servidor(config, base).run("stdio")
        else:
            import uvicorn

            from .servidor import criar_app_http

            uvicorn.run(criar_app_http(config, base), host=config.host, port=config.porta, proxy_headers=True)
        return 0

    if a.cmd == "ingerir":
        from .ingestao import ingerir_pasta

        rel = ingerir_pasta(
            base, a.pasta, tamanho=config.tamanho_trecho, sobreposicao=config.sobreposicao,
            remover_ausentes=not a.manter_ausentes, cofre_padrao=config.cofre_padrao,
        )
        print(f"novos/alterados: {len(rel.novos_ou_alterados)}  sem mudança: {len(rel.sem_mudanca)}  "
              f"removidos: {len(rel.removidos)}  erros: {len(rel.erros)}")
        for c in rel.novos_ou_alterados:
            print(f"  + {c}")
        for c in rel.removidos:
            print(f"  - {c}")
        for c, e in rel.erros.items():
            print(f"  ! {c}: {e}")
        return 1 if rel.erros else 0

    if a.cmd == "buscar":
        cofres = [a.cofre] if a.cofre else None
        for r in base.buscar(a.pergunta, limite=a.limite, cofres=cofres, setor=a.setor, atribuicao=a.atribuicao):
            hier = " > ".join(x for x in (r.cofre, r.setor, r.atribuicao) if x)
            print(f"[{r.pontuacao}] #{r.documento_id} {r.titulo} [{hier}] > {r.secao} ({r.status})")
            print("    " + r.texto[:300].replace("\n", " ") + ("..." if len(r.texto) > 300 else ""))
        return 0

    if a.cmd == "estrutura":
        for c in base.estrutura():
            print(f"{c['cofre']} ({c['documentos']})")
            for st in c["setores"]:
                print(f"  {st['setor'] or '(sem setor)'} ({st['documentos']})")
                for at in st["atribuicoes"]:
                    pend = f", {at['pendentes']} pendentes" if at["pendentes"] else ""
                    print(f"    {at['atribuicao'] or '(sem atribuição)'} ({at['documentos']}{pend})")
        return 0

    if a.cmd == "listar":
        for d in base.listar(cofres=[a.cofre] if a.cofre else None, origem=a.origem, status=a.status):
            hier = " > ".join(x for x in (d.cofre, d.setor, d.atribuicao) if x)
            print(f"#{d.id:<4} {d.status:<9} {d.origem:<11} {hier:<40} {d.titulo}"
                  + (f"  (por {d.autor})" if d.autor else ""))
        return 0

    if a.cmd == "ver":
        achado = base.obter(a.id)
        if not achado:
            print("não encontrado", file=sys.stderr)
            return 1
        doc, conteudo = achado
        print(json.dumps({k: v for k, v in doc.__dict__.items()}, ensure_ascii=False, indent=2))
        print(conteudo)
        return 0

    if a.cmd == "usuario":
        if a.acao == "criar":
            import getpass

            from .portal import hash_senha

            senha = getpass.getpass("Senha (mín. 10 caracteres): ")
            if len(senha) < 10 or senha != getpass.getpass("Repita a senha: "):
                print("senha curta ou diferente", file=sys.stderr)
                return 1
            cofres = [c for c in (a.cofres or "").split(",") if c.strip()] or None
            acesso = [x.strip() for x in (a.acesso or "").split(",") if x.strip()] or None
            base.salvar_usuario(a.email, a.nome, hash_senha(senha), cofres, acesso=acesso,
                                papel="admin" if a.admin else None)
            u = base.usuario(a.email)
            base.auditar("cli", "usuario.criar", a.email, {"papel": u["papel"], "acesso": u["acesso"]})
            print(f"ok ({u['papel']})")
        elif a.acao == "editar":
            kw = {}
            if a.nome:
                kw["nome"] = a.nome
            if a.papel:
                kw["papel"] = a.papel
            if a.acesso:
                kw["acesso"] = None if a.acesso.strip() == "todos" else [x.strip() for x in a.acesso.split(",")]
            ok = base.atualizar_usuario(a.email, **kw)
            if ok:
                base.auditar("cli", "usuario.editar", a.email, {k: v for k, v in kw.items()})
            print("ok" if ok else "não encontrado")
            return 0 if ok else 1
        elif a.acao == "listar":
            for us_ in base.usuarios():
                esc = "todos" if us_["acesso"] is None else ",".join(
                    "/".join(x for x in (e["cofre"], e.get("setor"), e.get("atribuicao")) if x) for e in us_["acesso"])
                print(f"{us_['email']:<35} {us_['papel']:<7} {'ativo' if us_['ativo'] else 'inativo':<8} "
                      f"{esc:<45} {us_['nome']}")
        elif a.acao == "desativar":
            ok = base.desativar_usuario(a.email)
            print("ok" if ok else "não encontrado")
            return 0 if ok else 1
        return 0

    if a.cmd == "cliente":
        if a.acao == "criar":
            try:
                base.salvar_oauth_cliente(a.client_id, a.nome, a.redirect)
            except ValueError as e:
                print(e, file=sys.stderr)
                return 1
            base.auditar("cli", "cliente.salvar", a.client_id, {"redirect_uris": a.redirect})
            print("ok")
        elif a.acao == "listar":
            for cl in base.oauth_clientes():
                print(f"{cl['client_id']:<28} {'ativo' if cl['ativo'] else 'inativo':<8} {cl['nome']:<25} "
                      f"{' '.join(cl['redirect_uris'])}")
        elif a.acao == "desativar":
            ok = base.desativar_oauth_cliente(a.client_id)
            if ok:
                base.auditar("cli", "cliente.desativar", a.client_id)
            print("ok" if ok else "não encontrado")
            return 0 if ok else 1
        return 0

    if a.cmd == "conexao":
        if a.acao == "listar":
            for cx in base.conexoes(a.email):
                est = "ativa" if cx["ativo"] else ("revogada" if cx["revogada_em"] else "expirada")
                print(f"#{cx['id']:<4} {est:<9} {cx['cliente_nome']:<22} {cx['email']:<30} "
                      f"{' '.join(cx['escopos']):<40} último uso {cx['ultimo_uso'] or '-'}")
        elif a.acao == "revogar":
            ok = base.revogar_conexao(a.id, ator="cli")
            print("ok" if ok else "não encontrada ou já revogada")
            return 0 if ok else 1
        return 0

    if a.cmd == "auditoria":
        for ev in base.auditoria(a.limite):
            det = json.dumps(ev["detalhes"], ensure_ascii=False) if ev["detalhes"] else ""
            print(f"{ev['quando']}  {ev['ator']:<25} {ev['acao']:<18} {ev['alvo'] or '':<25} {det}")
        return 0

    if a.cmd in ("aprovar", "rejeitar"):
        status = STATUS_APROVADO if a.cmd == "aprovar" else STATUS_REJEITADO
        ok = base.definir_status(a.id, status)
        print("ok" if ok else "não encontrado")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
