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
        config.banco, criar_embedder(config.modelo_embeddings, config.modelo_offline), max_embeddings_simultaneos=config.embeddings_simultaneos
    )


def diagnostico(config: Config) -> list[str]:
    """Configuração efetiva, sem segredos, com alertas. Rode na WSL e na VPS e compare:
    as únicas diferenças devem ser as da tabela de docs/VALIDACAO-LOCAL.md."""
    from . import __version__

    linhas = [
        f"versao: {__version__}",
        f"url_publica: {config.url_publica or '(vazia)'}",
        f"hosts_permitidos: {','.join(config.hosts_permitidos) or '(vazio)'}",
        f"cookie_seguro: {config.cookie_seguro}",
        f"oauth_registro: {config.oauth_registro}",
        f"oauth_access_segundos: {config.oauth_access_segundos}  oauth_refresh_dias: {config.oauth_refresh_dias}",
        f"tokens_legados: {len(config.tokens)}",
        f"modelo_embeddings: {config.modelo_embeddings}  offline: {config.modelo_offline}",
        f"estrutura: {config.estrutura or '(nenhuma)'}",
        f"aprendizado_exige_revisao: {config.aprendizado_exige_revisao}",
        f"limites: {config.requisicoes_por_minuto} req/min, {config.aprendizados_por_dia} aprendizados/dia",
        f"limpeza: a cada {config.limpeza_horas} h, auditoria {config.auditoria_dias or 'para sempre'} dias",
    ]
    alerta = lambda t: linhas.append("ATENÇÃO: " + t)  # noqa: E731
    if not config.url_publica.startswith("https://"):
        alerta("FOTON_URL_PUBLICA sem https:// (o emissor OAuth fica http)")
    if not config.hosts_permitidos:
        alerta("FOTON_HOSTS_PERMITIDOS vazio: proteção contra DNS rebinding desligada")
    if not config.cookie_seguro:
        alerta("FOTON_COOKIE_SEGURO=false: cookie da sessão anda sem HTTPS")
    if config.oauth_registro == "aberto":
        alerta("FOTON_OAUTH_REGISTRO=aberto: qualquer aplicativo se registra e já pode pedir login")
    if config.mcp_acesso == "aberto":
        alerta("FOTON_MCP_ACESSO=aberto: conexões OAuth sem agente cadastrado e tokens legados usam o MCP")
    elif config.tokens:
        linhas.append("FOTON_TOKENS preenchido, mas ignorado: FOTON_MCP_ACESSO=agentes aceita só agentes cadastrados")
    if config.tokens and config.mcp_acesso == "aberto":
        alerta("FOTON_TOKENS preenchido: tokens fixos (modo legado) dão acesso sem login de pessoa")
    if config.estrutura and not config.estrutura.exists():
        alerta(f"FOTON_ESTRUTURA aponta para {config.estrutura}, que não existe")
    if config.modelo_embeddings == "hash":
        alerta("FOTON_MODELO_EMBEDDINGS=hash: só para testes, a busca não entende significado")
    return linhas


def diagnostico_oauth(banco) -> list[str]:
    """Aplicativos OAuth e o agente de cada um: o motivo mais comum de o MCP recusar um login que deu certo.
    Lê o banco direto, só leitura, sem carregar o modelo de embeddings."""
    import sqlite3

    if not banco.exists():
        return []
    try:
        db = sqlite3.connect(f"file:{banco}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        vinculos = [dict(r) for r in db.execute(
            "SELECT k.client_id, k.nome, k.ativo, b.chave AS agente, b.situacao AS agente_situacao "
            "FROM oauth_clientes k LEFT JOIN agentes b ON b.oauth_client_id=k.client_id ORDER BY k.criado_em")]
        db.close()
    except sqlite3.Error as e:
        return [f"aplicativos OAuth: não consegui ler o banco ({e.__class__.__name__})"]
    linhas = []
    for v in vinculos:
        estado = "ativo" if v["ativo"] else "DESATIVADO ou aguardando aprovação"
        liga = f"agente {v['agente']} ({v['agente_situacao']})" if v["agente"] else "SEM AGENTE VINCULADO"
        linhas.append(f"app OAuth {v['nome']} [{v['client_id'][:8]}…] {estado} -> {liga}")
        if (not v["agente"] or v["agente_situacao"] != "ativo") and v["ativo"]:
            linhas.append(f"ATENÇÃO: o app {v['nome']} faz login, mas o MCP o recusa até ter um agente ATIVO vinculado")
    return linhas


class EsconderTokenDoAgente(logging.Filter):
    """O token da URL do agente vai no caminho (/a/ftag_...): não deixa ele chegar ao log de acesso."""

    def filter(self, record: logging.LogRecord) -> bool:
        from .api_agentes import esconder_token

        if record.args:
            record.args = tuple(esconder_token(a) if isinstance(a, str) else a for a in record.args)
        record.msg = esconder_token(str(record.msg))
        return True


def iniciar_limpeza(config: Config, base: Base) -> None:
    """Limpeza do banco em segundo plano: na subida e a cada `limpeza_horas` (0 = desligada)."""
    import threading
    import time

    if config.limpeza_horas <= 0:
        return
    log = logging.getLogger("foton.limpeza")

    def laco():
        while True:
            try:
                r = base.limpar(auditoria_dias=config.auditoria_dias)
                log.info("limpeza: %s", ", ".join(f"{k}={v}" for k, v in r.items()))
            except Exception:  # noqa: BLE001 - a limpeza nunca derruba o servidor
                log.exception("limpeza falhou")
            time.sleep(config.limpeza_horas * 3600)

    threading.Thread(target=laco, name="foton-limpeza", daemon=True).start()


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
    s.add_argument("--origem", choices=["documento", "aprendizado", "rotina"])
    s.add_argument("--status", choices=[STATUS_APROVADO, STATUS_PENDENTE, STATUS_REJEITADO])

    s = sub.add_parser("ver", help="mostra um documento")
    s.add_argument("id", type=int)
    for nome in ("aprovar", "rejeitar"):
        s = sub.add_parser(nome, help=f"{nome} um aprendizado gravado por agente")
        s.add_argument("id", type=int)

    sub.add_parser("gerar-token", help="gera um token aleatório para um agente")
    sub.add_parser("diagnostico", help="mostra a configuração efetiva (sem segredos) e alertas")
    s = sub.add_parser("limpar", help="apaga tokens vencidos, pedidos velhos e auditoria antiga")
    s.add_argument("--auditoria-dias", type=int, help="padrão: FOTON_AUDITORIA_DIAS (365); 0 = guarda tudo")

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
    s.add_argument("--permissoes", help='áreas separadas por vírgula (ex.: mapa,agentes_ver,agentes_criar); '
                                        '"padrao" volta ao padrão de membro. Ver: foton usuario permissoes')
    us.add_parser("listar")
    us.add_parser("permissoes", help="lista as permissões por área e o padrão de membro")
    s = us.add_parser("desativar", help="bloqueia a conta, encerra as sessões e invalida as conexões OAuth")
    s.add_argument("email")

    c = sub.add_parser("cliente", help="clientes OAuth (aplicativos/agentes que podem pedir login)")
    cs = c.add_subparsers(dest="acao", required=True)
    s = cs.add_parser("criar", help="cadastra ou atualiza um cliente público (PKCE, sem segredo)")
    s.add_argument("client_id")
    s.add_argument("--nome", required=True)
    s.add_argument("--redirect", action="append", required=True, help="URI de retorno exata (repita para várias)")
    cs.add_parser("listar")
    s = cs.add_parser("aprovar", help="libera um aplicativo que se registrou sozinho (ou reativa)")
    s.add_argument("client_id")
    s = cs.add_parser("desativar", help="desativa e revoga todas as conexões do cliente (aguardando = recusa)")
    s.add_argument("client_id")

    k = sub.add_parser("conexao", help="conexões OAuth autorizadas pelas pessoas")
    ks = k.add_subparsers(dest="acao", required=True)
    s = ks.add_parser("listar")
    s.add_argument("email", nargs="?")
    s = ks.add_parser("revogar")
    s.add_argument("id", type=int)

    e = sub.add_parser("empresa", help="empresas licenciadas (só elas movimentam informações)")
    es = e.add_subparsers(dest="acao", required=True)
    s = es.add_parser("adicionar", help="cadastra ou atualiza uma empresa")
    s.add_argument("cnpj")
    s.add_argument("--razao-social", required=True)
    s.add_argument("--apelido", help="nome curto que os agentes podem usar")
    s = es.add_parser("importar", help="importa de um arquivo CSV (cnpj;razao_social;apelido) ou YAML (lista de empresas)")
    s.add_argument("arquivo", type=Path)
    es.add_parser("listar")
    s = es.add_parser("desativar", help="tira a licença (os documentos antigos ficam, novos são recusados)")
    s.add_argument("cnpj")

    s = sub.add_parser("auditoria", help="últimas ações registradas")
    s.add_argument("--limite", type=int, default=50)

    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = Config.do_ambiente()

    if a.cmd == "gerar-token":
        print(secrets.token_urlsafe(32))
        return 0
    if a.cmd == "diagnostico":
        print("\n".join(diagnostico(config) + diagnostico_oauth(config.banco)))
        return 0

    base = _base(config)
    if a.cmd == "servir":
        if a.stdio:
            from .servidor import criar_servidor

            criar_servidor(config, base).run("stdio")
        else:
            import uvicorn

            from .servidor import criar_app_http

            iniciar_limpeza(config, base)
            logging.getLogger("uvicorn.access").addFilter(EsconderTokenDoAgente())
            uvicorn.run(criar_app_http(config, base), host=config.host, port=config.porta, proxy_headers=True)
        return 0

    if a.cmd == "limpar":
        dias = config.auditoria_dias if a.auditoria_dias is None else a.auditoria_dias
        for k, v in base.limpar(auditoria_dias=dias).items():
            print(f"{k:<16} {v}")
        return 0

    if a.cmd == "ingerir":
        from .ingestao import ingerir_pasta

        rel = ingerir_pasta(
            base, a.pasta, tamanho=config.tamanho_trecho, sobreposicao=config.sobreposicao,
            remover_ausentes=not a.manter_ausentes, cofre_padrao=config.cofre_padrao,
            isentos=tuple(config.empresas_isentos), contato=config.licenca_contato,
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

    if a.cmd == "empresa":
        from .empresas import formatar_cnpj, so_digitos

        if a.acao == "adicionar":
            try:
                emp = base.salvar_empresa(a.cnpj, a.razao_social, a.apelido)
            except ValueError as err:
                print(err, file=sys.stderr)
                return 1
            base.auditar("cli", "empresa.salvar", emp["cnpj"], {"razao_social": emp["razao_social"]})
            print(f"{emp['cnpj_formatado']}  {emp['razao_social']}")
            return 0
        if a.acao == "importar":
            import csv
            import io

            import yaml

            texto = a.arquivo.read_text(encoding="utf-8-sig")
            if a.arquivo.suffix.lower() in (".yaml", ".yml"):
                bruto = yaml.safe_load(texto) or []
                bruto = bruto.get("empresas", []) if isinstance(bruto, dict) else bruto
                linhas = [(str(x.get("cnpj", "")), str(x.get("razao_social", "")), x.get("apelido")) for x in bruto]
            else:
                amostra = texto.splitlines()[0] if texto else ""
                rd = csv.DictReader(io.StringIO(texto), delimiter=";" if ";" in amostra else ",")
                linhas = [(r.get("cnpj", ""), r.get("razao_social", ""), r.get("apelido")) for r in rd]
            erros = 0
            for cnpj, razao, apelido in linhas:
                try:
                    emp = base.salvar_empresa(cnpj, razao, apelido)
                    print(f"+ {emp['cnpj_formatado']}  {emp['razao_social']}")
                except ValueError as err:
                    erros += 1
                    print(f"! {cnpj} {razao}: {err}", file=sys.stderr)
            base.auditar("cli", "empresa.importar", None, {"total": len(linhas), "erros": erros})
            return 1 if erros else 0
        if a.acao == "listar":
            for emp in base.empresas():
                print(f"{emp['cnpj_formatado']}  {'ativa  ' if emp['ativa'] else 'inativa'}  {emp['razao_social']}"
                      + (f"  ({emp['apelido']})" if emp["apelido"] else ""))
            return 0
        if a.acao == "desativar":
            ok = base.desativar_empresa(a.cnpj)
            if ok:
                base.auditar("cli", "empresa.desativar", so_digitos(a.cnpj))
            print("desativada" if ok else "não encontrada ou já inativa")
            return 0 if ok else 1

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
            if a.permissoes:
                kw["permissoes"] = None if a.permissoes.strip() == "padrao" else [
                    x.strip() for x in a.permissoes.split(",") if x.strip()]
            try:
                ok = base.atualizar_usuario(a.email, **kw)
            except ValueError as e:
                print(e, file=sys.stderr)
                return 1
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
                print(f"{'':<35} permissões: {','.join(us_['permissoes_efetivas']) or 'nenhuma'}")
        elif a.acao == "permissoes":
            from . import permissoes

            for c in permissoes.catalogo():
                print(f"{c['chave']:<14} {'padrão' if c['padrao_membro'] else '':<7} {c['nome']}: {c['descricao']}")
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
                print(f"{cl['client_id']:<38} {cl['situacao']:<11} {cl['cadastro']:<11} {cl['nome']:<25} "
                      f"{' '.join(cl['redirect_uris'])}")
        elif a.acao == "aprovar":
            ok = base.aprovar_oauth_cliente(a.client_id, "cli")
            if ok:
                base.auditar("cli", "cliente.aprovar", a.client_id)
            print("ok" if ok else "não encontrado")
            return 0 if ok else 1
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
