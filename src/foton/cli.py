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
    us.add_parser("listar")
    s = us.add_parser("desativar", help="bloqueia a conta e encerra as sessões")
    s.add_argument("email")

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
            base.salvar_usuario(a.email, a.nome, hash_senha(senha), cofres)
            print("ok")
        elif a.acao == "listar":
            for us_ in base.usuarios():
                cof = ",".join(us_["cofres"]) if us_["cofres"] is not None else "todos"
                print(f"{us_['email']:<35} {'ativo' if us_['ativo'] else 'inativo':<8} {cof:<30} {us_['nome']}")
        elif a.acao == "desativar":
            ok = base.desativar_usuario(a.email)
            print("ok" if ok else "não encontrado")
            return 0 if ok else 1
        return 0

    if a.cmd in ("aprovar", "rejeitar"):
        status = STATUS_APROVADO if a.cmd == "aprovar" else STATUS_REJEITADO
        ok = base.definir_status(a.id, status)
        print("ok" if ok else "não encontrado")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
