"""Servidor MCP do Fóton.

Ferramentas expostas aos agentes:
  - identidade            : quem é o agente, de quem é o token e o escopo dele
  - estrutura_conhecimento: árvore cofre > setor > atribuição
  - buscar_conhecimento  : busca híbrida (significado + palavras) na base
  - ler_documento        : texto completo de um documento
  - listar_documentos    : o que existe na base
  - gravar_aprendizado   : o agente registra algo novo que aprendeu
  - meu_agente              : (agente cadastrado) definição publicada, regra de ouro e o que ele consome
  - propor_melhoria_agente  : (agente cadastrado) proposta de melhoria da própria definição
  - avisar_memoria_local : (agente cadastrado) registra que alguém pediu memória local (regra de ouro)

Aprovar/rejeitar aprendizados e ingerir documentos ficam só na linha de
comando (foton ...), fora do alcance dos agentes.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from . import __version__
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions

from . import catalogo
from . import permissoes
from .api_agentes import criar_api_agentes, reescrever_mcp_do_agente
from .auth import LimitePorAgente, agente_do_token
from .base import STATUS_APROVADO, STATUS_PENDENTE, STATUS_REJEITADO, Base, normalizar
from .base_agentes import CLIENTES_AGENTE, TIPOS_AGENTE
from .config import AGENTE_LOCAL, Agente, Config
from .empresas import EmpresaNaoLicenciada, mensagem_licenca
from .portal import criar_portal, e_rota_do_portal
from .oauth import ESCOPO_LER, ESCOPO_PROPOR, ESCOPOS, FotonOAuth
from .trechos import dividir

INSTRUCOES = """\
Fóton é a base de conhecimento da SmartSun Energia: rotinas, processos,
regras e aprendizados da equipe, organizados em cofre > setor > atribuição
(ex.: administrativo > financeiro > contas-a-pagar). Use estrutura_conhecimento
para ver o que existe. Antes de executar uma rotina da empresa, use
buscar_conhecimento para encontrar como a SmartSun faz e cite o título do
documento usado. Trechos com status "pendente" foram gravados por agentes e
ainda não revisados por uma pessoa: use com cautela. Quando descobrir algo
novo e útil (uma exceção, um atalho, uma correção), registre com
gravar_aprendizado.
"""

INSTRUCOES = (INSTRUCOES + "\n" + catalogo.REGRA_DE_OURO + "\n\n" + catalogo.REGRA_CREDENCIAIS + "\n\n"
              + catalogo.GUIA_DE_AJUDA + "\n\n" + catalogo.FERRAMENTA_CERTA + "\n\nQuando pedirem para criar um agente: chame meu_agente e siga a skill criar-agente (em skills_padrao): "
              "uma entrevista curta, uma pergunta por vez, com exemplos se a pessoa errar; resuma, peça confirmação e só então "
              "crie o agente e use submeter_agente. Resumo dos passos: " + " ".join(catalogo.COMO_CRIAR_AGENTES["passos"]) + "\n")


def _slug(texto: str) -> str:
    return normalizar(texto)[:60] if normalizar(texto) else "aprendizado"


def _resultado(r) -> dict[str, Any]:
    return {
        "documento_id": r.documento_id,
        "titulo": r.titulo,
        "cofre": r.cofre,
        "setor": r.setor,
        "atribuicao": r.atribuicao,
        "secao": r.secao,
        "origem": r.origem,
        "status": r.status,
        "texto": r.texto,
        "pontuacao": r.pontuacao,
    }


def _token_da_requisicao(ctx: Context | None) -> AccessToken | None:
    """Access token validado pelo SDK para esta requisição (None em stdio/testes)."""
    try:
        req = ctx.request_context.request if ctx is not None else None
    except (ValueError, AttributeError):
        req = None
    usuario = getattr(req, "scope", {}).get("user") if req is not None else None
    if isinstance(usuario, AuthenticatedUser):
        return usuario.access_token
    return get_access_token()


def _erro_da_url_do_agente(base: Base, caminho: str):
    """Resposta clara para a URL do agente que não vale. Sem 401: ele faria o cliente tentar um login OAuth que
    não resolve, e o erro real ficaria escondido. None se a URL vale."""
    import re

    m = re.match(r"^/a/(ftag_[A-Za-z0-9_-]{20,90})/mcp/?$", caminho)
    if not m:
        return None
    cadastro = base.agente_por_token(m.group(1))
    if not cadastro:
        status, msg = 404, ("URL do agente inválida ou revogada. Peça uma URL nova no portal do Fóton "
                            "(Agentes > o agente > Gerar URL nova) e troque no cliente.")
    elif cadastro["situacao"] != "ativo":
        status, msg = 403, f"O agente está {cadastro['situacao']}. Peça a um administrador para ativá-lo em Fóton > Agentes."
    else:
        dono = base.usuario(cadastro["dono"])
        if dono and dono["ativo"]:
            return None
        status, msg = 403, "A conta da pessoa dona do agente está desativada. Fale com um administrador do Fóton."
    base.auditar("sistema", "mcp.recusado", "url-do-agente", {"motivo": msg, "status": status})
    return JSONResponse({"erro": msg, "o_que_fazer": "Não use login OAuth com esta URL: ela não é de login."},
                        status_code=status, headers={"Cache-Control": "no-store"})


def criar_servidor(config: Config, base: Base, *, oauth: bool = False) -> MCPServer:
    kw: dict[str, Any] = {}
    if oauth:
        url = config.url_oauth
        kw["auth_server_provider"] = FotonOAuth(config, base)
        kw["auth"] = AuthSettings(
            issuer_url=url,
            resource_server_url=f"{url}/mcp",
            service_documentation_url=f"{url}/",
            required_scopes=[ESCOPO_LER],
            client_registration_options=ClientRegistrationOptions(
                enabled=config.oauth_registro_aberto, valid_scopes=ESCOPOS, default_scopes=ESCOPOS
            ),
            revocation_options=RevocationOptions(enabled=True),
            validate_token_resource=False,
        )
    mcp = MCPServer(name="foton", title="Fóton", version=__version__, instructions=INSTRUCOES, **kw)

    def _agente(ctx: Context | None) -> Agente:
        tok = _token_da_requisicao(ctx)
        if tok is None:
            try:
                headers = ctx.headers if ctx is not None else None
            except ValueError:
                headers = None
            if headers and headers.get("authorization"):  # sem OAuth configurado: token legado
                agente = agente_do_token(headers.get("authorization"), config.tokens)
                if agente is None:
                    raise PermissionError("token inválido")
                return agente
            return AGENTE_LOCAL  # stdio: uso local, sem restrição
        claims = tok.claims or {}
        if claims.get("agente_id"):  # agente cadastrado no portal (URL do agente ou OAuth vinculado)
            cadastro = base.agente(claims["agente_id"])
            agente = catalogo.agente_do_cadastro(base, cadastro, tok.subject, token_id=claims.get("conexao_id"),
                                           escopos=frozenset(tok.scopes)) if cadastro else None
            if agente is None:
                raise PermissionError("agente pausado, arquivado ou dono desativado")
            return agente
        if "legado" in claims:
            agente = next((b for b in config.tokens.values() if b.nome == claims["legado"]), None)
            if agente is None:
                raise PermissionError("token inválido")
            return agente
        u = base.usuario(tok.subject or "")
        if not u or not u["ativo"]:
            raise PermissionError("usuário desativado")
        cliente = base.oauth_cliente(tok.client_id)
        nome = f"{cliente['nome'] if cliente else tok.client_id} ({u['email']})"
        return Agente.do_acesso(nome, u["acesso"], dono=u["email"], token_id=claims.get("conexao_id"),
                             escopos=frozenset(tok.scopes))

    def _selecao(agente: Agente):
        return (agente.nos, agente.documentos) if agente.restrito else None

    def _cadastro(agente: Agente) -> dict:
        if agente.agente_id is None:
            raise PermissionError("Ferramenta só para agentes cadastrados no portal do Fóton")
        c = base.agente(agente.agente_id)
        if not c:
            raise PermissionError("agente não encontrado")
        return c

    def _cofres(agente: Agente, cofre: str | None) -> list[str] | None:
        """Cofres em que a operação pode atuar (None = todos)."""
        if cofre:
            c = normalizar(cofre)
            if not agente.pode(c):
                raise PermissionError(f"Sem acesso ao cofre '{cofre}'")
            return [c]
        return None if agente.cofres is None else sorted(agente.cofres)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def identidade(ctx: Context | None = None) -> dict[str, Any]:
        """Quem é você para o Fóton: nome do agente, usuário dono do token, cofres que pode ler
        e onde pode gravar aprendizados. Chame no início para saber o seu escopo."""
        agente = _agente(ctx)
        return {
            "agente": agente.nome,
            "dono": agente.dono,
            "papel_da_pessoa": catalogo.papel_da_pessoa(base, agente.dono),
            "cofres_leitura": "todos" if agente.cofres is None else sorted(agente.cofres),
            "gravacao": agente.escopo_texto(),
            "escopos": "todos" if agente.escopos is None else sorted(agente.escopos),
        }

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def estrutura_conhecimento(ctx: Context | None = None) -> list[dict[str, Any]]:
        """Mostra como o conhecimento está organizado: cofres > setores > atribuições,
        com o número de documentos em cada um. Só aparecem os cofres a que você tem acesso."""
        agente = _agente(ctx)
        return base.estrutura(_cofres(agente, None), selecao=_selecao(agente))

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def buscar_conhecimento(
        pergunta: str,
        cofre: str | None = None,
        setor: str | None = None,
        atribuicao: str | None = None,
        limite: int = 5,
        incluir_pendentes: bool = True,
        ctx: Context | None = None,
    ) -> list[dict[str, Any]]:
        """Busca na base de conhecimento da SmartSun os trechos mais relevantes.

        Args:
            pergunta: o que você quer saber, em linguagem natural.
            cofre: limita a um cofre (ex.: "administrativo"). Sem ele, busca em todos os seus cofres.
            setor: filtra por setor dentro do cofre (ex.: "financeiro"). Opcional.
            atribuicao: filtra por atribuição dentro do setor (ex.: "contas-a-pagar"). Opcional.
            limite: quantos trechos devolver (1 a 20).
            incluir_pendentes: inclui aprendizados de agentes ainda não revisados.
        """
        agente = _agente(ctx)
        cofres = _cofres(agente, cofre)
        status = (STATUS_APROVADO, STATUS_PENDENTE) if incluir_pendentes else (STATUS_APROVADO,)
        if config.aprendizado_exige_revisao:
            status = (STATUS_APROVADO,)
        resultados = base.buscar(
            pergunta, limite=max(1, min(limite, 20)), cofres=cofres, setor=setor,
            atribuicao=atribuicao, status_aceitos=status, selecao=_selecao(agente),
        )
        return [_resultado(r) for r in resultados]

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def ler_documento(documento_id: int, ctx: Context | None = None) -> dict[str, Any]:
        """Devolve o texto completo de um documento da base (use o documento_id da busca)."""
        achado = base.obter(documento_id)
        agente = _agente(ctx)
        if achado is None or achado[0].status == STATUS_REJEITADO or not agente.pode_ler(
            achado[0].cofre, achado[0].setor, achado[0].atribuicao, achado[0].id
        ):
            raise ValueError(f"Documento {documento_id} não encontrado")
        doc, conteudo = achado
        return {
            "documento_id": doc.id,
            "titulo": doc.titulo,
            "cofre": doc.cofre,
            "setor": doc.setor,
            "atribuicao": doc.atribuicao,
            "origem": doc.origem,
            "status": doc.status,
            "autor": doc.autor,
            "tags": doc.tags,
            "atualizado_em": doc.atualizado_em,
            "conteudo": conteudo,
        }

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def listar_documentos(
        cofre: str | None = None,
        setor: str | None = None,
        atribuicao: str | None = None,
        origem: str | None = None,
        ctx: Context | None = None,
    ) -> list[dict[str, Any]]:
        """Lista os documentos da base.

        Args:
            cofre, setor, atribuicao: filtros opcionais da hierarquia.
            origem: "documento" (escrito pela equipe) ou "aprendizado" (gravado por agente). Opcional.
        """
        agente = _agente(ctx)
        docs = base.listar(cofres=_cofres(agente, cofre), setor=setor, atribuicao=atribuicao, origem=origem,
                           selecao=_selecao(agente))
        return [
            {
                "documento_id": d.id,
                "titulo": d.titulo,
                "cofre": d.cofre,
                "setor": d.setor,
                "atribuicao": d.atribuicao,
                "origem": d.origem,
                "status": d.status,
                "atualizado_em": d.atualizado_em,
            }
            for d in docs
            if d.status != STATUS_REJEITADO
        ]

    def _recusa_gravacao(agente: Agente, cofre_n: str, setor: str | None, atribuicao: str | None) -> dict[str, Any]:
        """Recusa de gravação que diz o que fazer, conforme o agente tenha ou não onde gravar."""
        onde = agente.escopo_texto() if agente.escrita else []
        pedido = "/".join(x for x in (cofre_n, normalizar(setor), normalizar(atribuicao)) if x)
        if not onde:
            return _recusa(
                f"Este agente não tem permissão para gravar em {pedido}: no cadastro dele não há um lugar de gravação.",
                "Peça a um administrador do Fóton: portal > Agentes > abra este agente > Editar cadastro > \"Onde grava "
                "aprendizados\" > escolha o setor ou a atribuição > Salvar. Depois tente de novo. Enquanto isso, "
                "não grave por outro caminho: diga à pessoa que o documento ficou pendente dessa permissão.",
                {"onde_grava": "administrativo/financeiro"})
        return _recusa(
            f"Este agente só pode gravar em: {', '.join(onde)}. O pedido era {pedido}.",
            "Use o cofre, o setor e a atribuição desse lugar (veja a ferramenta identidade). Se o conteúdo precisa ir "
            "para outro lugar, peça a um administrador que amplie o cadastro do agente (portal > Agentes > Editar cadastro).",
            {"cofre": onde[0].split("/")[0], "setor": (onde[0].split("/") + [None, None])[1]})

    def _registrar_documento(agente: Agente, *, titulo: str, conteudo: str, setor: str, atribuicao: str | None,
                             cofre: str | None, tags: list[str] | None, fonte: str | None, origem: str,
                             pasta: str, minimo: int, empresa: str | None = None) -> dict[str, Any]:
        if agente.escopos is not None and ESCOPO_PROPOR not in agente.escopos:
            raise PermissionError("Esta conexão não tem o escopo conhecimento:propor")
        cofre_n = normalizar(cofre) or normalizar(config.cofre_padrao)
        _cofres(agente, cofre_n)
        titulo = titulo.strip()
        conteudo = conteudo.strip()
        if len(titulo) < 3 or len(conteudo) < minimo:
            return _recusa(f"Título (mín. 3 caracteres) e conteúdo (mín. {minimo}) são obrigatórios.",
                           "Escreva um título curto e um conteúdo completo, que outra pessoa entenda sem contexto.",
                           {"titulo": "Pagamento em feriado", "conteudo": "Quando o vencimento cair em feriado, pagar no próximo dia útil."})
        if len(conteudo) > 20_000:
            return _recusa("Conteúdo muito longo (máx. 20.000 caracteres).", "Divida em documentos menores, um assunto por vez.")
        if not normalizar(setor):
            return _recusa("Faltou informar o setor.", "Informe o setor (veja estrutura_conhecimento ou identidade).", "financeiro")
        if not agente.pode_gravar(cofre_n, normalizar(setor), normalizar(atribuicao)):
            return _recusa_gravacao(agente, cofre_n, setor, atribuicao)
        hoje = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        if agente is not AGENTE_LOCAL and base.aprendizados_desde(agente.nome, hoje.isoformat(timespec="seconds")) >= (
            config.aprendizados_por_dia
        ):
            raise PermissionError(f"Limite de {config.aprendizados_por_dia} aprendizados por dia atingido")

        try:
            empresa_cnpj = base.resolver_empresa(empresa, cofre=cofre_n, setor=setor, isentos=config.empresas_isentos,
                                                 contato=config.licenca_contato)
        except EmpresaNaoLicenciada as e:
            return _recusa(str(e), "Informe o campo empresa com o CNPJ, a razão social ou o apelido de uma empresa "
                                   "licenciada (veja a ferramenta listar_empresas). Se a empresa não consta, não grave: "
                                   "repasse esta mensagem à pessoa.")

        relacionados: dict[int, str] = {}
        for r in base.buscar(f"{titulo}\n{conteudo}", limite=10, cofres=[cofre_n], setor=setor):
            relacionados.setdefault(r.documento_id, r.titulo)
            if len(relacionados) == 3:
                break
        texto = f"# {titulo}\n\n{conteudo}"
        if fonte:
            texto += f"\n\nFonte: {fonte}"
        carimbo = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        try:
            doc_id, _ = base.salvar_documento(
                caminho=f"{cofre_n}/{pasta}/{carimbo}-{_slug(titulo)}",
                titulo=titulo,
                conteudo=texto,
                trechos=dividir(texto, config.tamanho_trecho, config.sobreposicao),
                cofre=cofre_n,
                setor=setor,
                atribuicao=atribuicao,
                origem=origem,
                status=STATUS_PENDENTE,
                autor=agente.nome,
                tags=tags or [],
                empresa=empresa_cnpj,
            )
        except ValueError as e:
            if "segredo" not in str(e):
                raise
            return _recusa(str(e), "Apague a senha, chave ou token do texto e descreva só o que foi aprendido, sem o valor. "
                                   "Explique à pessoa que credenciais ficam no cofre do OpenBot ou do GrokBot, nunca no Fóton.",
                           {"titulo": "Como entrar no Omie", "conteudo": "O acesso ao Omie usa o login da equipe; peça o acesso ao responsável."})
        return {
            "documento_id": doc_id,
            "status": STATUS_PENDENTE,
            "autor": agente.nome,
            "cofre": cofre_n,
            "setor": normalizar(setor),
            "atribuicao": normalizar(atribuicao),
            "empresa": empresa_cnpj,
            "relacionados": [{"documento_id": i, "titulo": t} for i, t in relacionados.items()],
        }

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def listar_empresas(ctx: Context | None = None) -> dict[str, Any]:
        """Lista as empresas licenciadas: só elas têm direito de movimentar informações no Fóton.
        Use o CNPJ, a razão social ou o apelido no campo empresa de gravar_aprendizado e propor_documento."""
        _agente(ctx)
        return {
            "empresas": [{k: e[k] for k in ("cnpj_formatado", "razao_social", "apelido")} for e in base.empresas(so_ativas=True)],
            "isentas_da_regra": config.empresas_isentos,
            "aviso": mensagem_licenca(config.licenca_contato),
        }

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False))
    def gravar_aprendizado(
        titulo: str,
        conteudo: str,
        setor: str,
        atribuicao: str | None = None,
        cofre: str | None = None,
        tags: list[str] | None = None,
        fonte: str | None = None,
        empresa: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        """Registra na base um aprendizado novo (exceção, correção, atalho, regra descoberta).

        Escreva de forma que outra pessoa ou agente entenda sem contexto: o que,
        quando se aplica e por quê. O aprendizado entra como "pendente" até
        uma pessoa revisar.

        Args:
            titulo: resumo curto do aprendizado.
            conteudo: o aprendizado em si, em texto (Markdown é bem-vindo).
            setor: setor a que se aplica (ex.: "financeiro"). Veja estrutura_conhecimento.
            atribuicao: atribuição dentro do setor (ex.: "contas-a-pagar"). Opcional.
            cofre: cofre de destino. Padrão: "administrativo".
            tags: palavras-chave opcionais.
            fonte: de onde veio (ex.: "conversa com Fulano em 12/12", "erro no Omie"). Opcional.
            empresa: empresa licenciada a que se refere (CNPJ, razão social ou apelido; veja listar_empresas).
                Obrigatória fora do cofre comercial: informação de empresa não licenciada é recusada.

        Nunca inclua senhas, tokens ou chaves: o texto com cara de credencial é recusado.
        """
        agente = _agente(ctx)
        return _registrar_documento(agente, titulo=titulo, conteudo=conteudo, setor=setor, atribuicao=atribuicao,
                                    cofre=cofre, tags=tags, fonte=fonte, origem="aprendizado",
                                    pasta="aprendizados", minimo=20, empresa=empresa)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False))
    def propor_documento(
        titulo: str,
        conteudo: str,
        setor: str,
        atribuicao: str | None = None,
        cofre: str | None = None,
        tags: list[str] | None = None,
        fonte: str | None = None,
        empresa: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        """Propõe um DOCUMENTO NOVO para o cofre, como uma rotina ou tarefa (por exemplo "Monitoramento de
        e-mails do financeiro"). Entra como pendente: uma pessoa revisa e aprova no portal. Use esta ferramenta
        quando a pessoa pedir para CRIAR uma rotina, tarefa ou documento na base. Para registrar algo que você
        aprendeu numa conversa, use gravar_aprendizado. Para mudar o SEU comportamento (instruções, regras),
        use propor_melhoria_agente: nunca para criar documentos.

        Escreva a rotina com seções claras: objetivo, quando acontece, passo a passo, regras e exceções,
        ferramentas usadas e o que precisa de aprovação humana. Nunca inclua senhas, chaves ou tokens.

        Args:
            titulo: nome da rotina ou documento.
            conteudo: o texto completo, em Markdown.
            setor: setor onde ele fica (ex.: "financeiro"). Pode gravar no setor inteiro se o seu cadastro permitir.
            atribuicao: atribuição dentro do setor, ou vazio para ficar na raiz do setor.
            cofre: cofre de destino. Padrão: "administrativo".
            tags: palavras-chave opcionais.
            fonte: de onde veio o pedido (ex.: "pedido do Glaucio em 15/12"). Opcional.
            empresa: empresa licenciada a que a rotina se refere (CNPJ, razão social ou apelido; veja listar_empresas).
                Obrigatória fora do cofre comercial: informação de empresa não licenciada é recusada.
        """
        agente = _agente(ctx)
        return _registrar_documento(agente, titulo=titulo, conteudo=conteudo, setor=setor, atribuicao=atribuicao,
                                    cofre=cofre, tags=tags, fonte=fonte, origem="rotina", pasta="rotinas", minimo=50, empresa=empresa)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def meu_agente(ctx: Context | None = None) -> dict[str, Any]:
        """Sua definição publicada no Fóton (instruções, regras, skills), a regra de ouro e o
        conhecimento que você consome. Siga sempre esta versão; ela muda só pelo portal."""
        agente = _agente(ctx)
        c = _cadastro(agente)
        versao = base.agente_versao(c["id"])
        definicao = {**catalogo.DEFINICAO_INICIAL, **(versao["definicao"] if versao else {})}
        definicao["credenciais"] = catalogo.validar_credenciais(definicao["credenciais"])
        return {
            "agente": {k: c[k] for k in ("chave", "nome", "descricao", "tipo", "cliente")},
            "versao": c["versao"],
            "papel_da_pessoa": catalogo.papel_da_pessoa(base, agente.dono),
            "regra_de_ouro": catalogo.REGRA_DE_OURO,
            "regra_credenciais": catalogo.REGRA_CREDENCIAIS,
            "credenciais_necessarias": definicao["credenciais"],
            "permissoes_recomendadas": catalogo.permissoes_recomendadas(c["tipo"], definicao["credenciais"]),
            "se_algo_der_errado": catalogo.SE_ALGO_DER_ERRADO,
            "como_criar_agentes": catalogo.COMO_CRIAR_AGENTES,
            "skills_padrao": [{k: x[k] for k in ("nome", "descricao", "conteudo")} for x in catalogo.skills_padrao(base)],
            "definicao": definicao,
            "consumo": c["consumo"],
            "gravacao": c["gravacao"],
            "documentos": catalogo.documentos_do_agente(base, c, agente),
        }

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False))
    def propor_melhoria_agente(
        titulo: str,
        descricao: str,
        definicao: dict[str, Any] | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        """Propõe uma melhoria no SEU comportamento (instruções, regras, observações, skills). NÃO serve
        para criar rotinas ou documentos do cofre: para isso use propor_documento. Uma pessoa revisa no
        portal; agente do tipo admin tem aprovadas na hora só as mudanças de instruções, regras e observações.
        Use também quando alguém pedir para você guardar uma instrução nova: em vez de memória local, proponha aqui.

        Args:
            titulo: resumo curto da melhoria.
            descricao: o que mudar e por quê (mín. 20 caracteres se não enviar definicao).
            definicao: opcional, a definição COMPLETA proposta (mesmo formato de meu_agente().definicao).
        """
        agente = _agente(ctx)
        c = _cadastro(agente)
        if agente.escopos is not None and ESCOPO_PROPOR not in agente.escopos:
            raise PermissionError("Esta conexão não tem o escopo conhecimento:propor")
        try:
            return catalogo.registrar_proposta(base, c, titulo=titulo, descricao=descricao, definicao=definicao,
                                               autor=f"agente:{c['chave']}", origem="agente")
        except ValueError as e:
            return _recusa(str(e), "Corrija o campo citado (sem senhas, chaves ou tokens) e envie de novo. Explique à pessoa "
                                   "o que estava errado, com um exemplo.",
                           {"titulo": "Incluir regra de feriado", "descricao": "Quando o vencimento cair em feriado, pagar no próximo dia útil."})

    def _recusa(erro: str, o_que_fazer: str, exemplo: Any = None) -> dict[str, Any]:
        """Resposta de recusa didática: o agente lê, explica à pessoa e tenta de novo corrigido."""
        r: dict[str, Any] = {"ok": False, "erro": erro, "o_que_fazer": o_que_fazer,
                             "ajuda": "Explique à pessoa em português simples, passo a passo, e refaça depois de corrigir."}
        if exemplo is not None:
            r["exemplo_correto"] = exemplo
        return r

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False))
    def submeter_agente(
        nome: str,
        descricao: str,
        instrucoes: str,
        cliente: str | None = None,
        tipo: str = "normal",
        consumo: list[dict[str, Any]] | None = None,
        credenciais: list[dict[str, Any]] | None = None,
        observacoes: str | None = None,
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        """Submete ao portal do Fóton um agente que você acabou de criar no OpenBot ou no GrokBot.

        Fica AGUARDANDO APROVAÇÃO de um administrador (sem URL e sem acesso ao conhecimento até lá). É aprovado
        na hora só quando você é um agente do tipo admin e a pessoa também é administradora; nesse caso a resposta
        traz a URL do novo agente: coloque-a direto na configuração do agente, SEM repeti-la no chat.
        Se algo estiver errado, a resposta traz ok=false, o que houve, o que fazer e um exemplo correto.

        Args:
            nome: nome do agente (3 a 80 caracteres). Ex.: "Leitor Financeiro".
            descricao: para que serve, em uma frase.
            instrucoes: o que o agente deve fazer, em linguagem natural.
            cliente: serviço onde o agente foi criado: openbot, grokbot ou outro. Padrão: o seu.
            tipo: tipo pretendido, "normal" (padrão) ou "admin" (só para administradores).
            consumo: o que ele consome da memória do Fóton, lista de nós como
                {"cofre": "administrativo", "setor": "financeiro", "atribuicao": "contas-a-pagar"}
                ou {"documento": 12}. Veja estrutura_conhecimento. Só o que a pessoa já pode ler.
            credenciais: credenciais NECESSÁRIAS, cada uma com servico (site), tipo (login, chave_api, token, outro),
                quantidade (número ou "variavel"), nome, descricao, onde_obter, escopo_minimo, obrigatoria.
                NUNCA inclua o valor: ele é recusado.
            observacoes: texto livre que entra nas regras depois da regra de ouro.
        """
        agente = _agente(ctx)
        c = _cadastro(agente)
        exemplo = catalogo.COMO_CRIAR_AGENTES["exemplo"]
        pessoa = base.usuario(agente.dono) or {}
        pessoa_admin = pessoa.get("papel") == "admin" and bool(pessoa.get("ativo"))
        try:
            if not permissoes.tem(pessoa, "agentes_criar"):
                return _recusa("A pessoa dona deste agente não tem permissão para criar agentes no Fóton.",
                               "Só administradores (ou quem recebeu a permissão \"Criar agentes\") cadastram agentes. "
                               "Peça a um administrador.")
            if base.contar_agentes_aguardando(agente.dono) >= 5:
                return _recusa("Já existem 5 agentes seus aguardando aprovação.",
                               "Peça a um administrador para aprovar ou recusar os pendentes em Fóton > Agentes e tente de novo.")
            nome = (nome or "").strip()
            if not (3 <= len(nome) <= 80):
                return _recusa("O nome precisa ter de 3 a 80 caracteres.", "Escolha um nome curto e claro.", exemplo["nome"])
            cliente = cliente or c["cliente"]
            if cliente not in CLIENTES_AGENTE:
                return _recusa(f"O serviço \"{cliente}\" não existe no Fóton.", f"Use um destes: {', '.join(CLIENTES_AGENTE)}.", "openbot")
            if tipo not in TIPOS_AGENTE:
                return _recusa(f"O tipo \"{tipo}\" não existe.", "Use \"normal\" ou \"admin\".", "normal")
            if tipo == "admin" and not pessoa_admin:
                return _recusa("Só administradores do Fóton podem ter agentes do tipo admin.",
                               "Submeta como \"normal\". Um administrador pode mudar o tipo depois, no portal.", "normal")
            if not (instrucoes or "").strip():
                return _recusa("Faltaram as instruções do agente.", "Escreva, em linguagem natural, o que o agente deve fazer.",
                               exemplo["instrucoes"])
            definicao = catalogo.validar_definicao({"instrucoes": instrucoes, "credenciais": credenciais or [],
                                                    "observacoes": observacoes or ""})
            descricao = catalogo.validar_texto(descricao, "descricao", 500)
            leitor = Agente.do_acesso(pessoa["email"], None if pessoa.get("papel") == "admin" else pessoa.get("acesso")) \
                if pessoa else None
            if leitor is None:
                return _recusa("Não achei a conta da pessoa no Fóton.", "Peça ao administrador para conferir o cadastro dela.")
            nos = catalogo.validar_consumo(consumo, leitor, base) if consumo else []
        except ValueError as e:
            msg = str(e)
            if "segredo" in msg:
                return _recusa(msg, "Apague o valor da senha, chave ou token. O Fóton só guarda o serviço, o tipo e a "
                                    "quantidade; o valor a pessoa cadastra no cofre do OpenBot ou do GrokBot.",
                               exemplo["credenciais"])
            return _recusa(msg, "Corrija o campo citado e envie de novo. Se não souber como, mostre este exemplo à pessoa.",
                           exemplo)
        automatico = c["tipo"] == "admin" and pessoa_admin
        raiz = (normalizar(nome) or "agente")[:50]
        for i in range(1, 100):
            chave = raiz if i == 1 else f"{raiz}-{i}"
            try:
                agente_id, token = base.criar_agente(chave=chave, nome=nome, descricao=descricao, dono=agente.dono, tipo=tipo,
                                               cliente=cliente, consumo=nos, gravacao=None, definicao=definicao,
                                               aguardando=not automatico, autor=f"agente:{c['chave']}")
                break
            except ValueError:
                continue
        else:
            return _recusa("Não consegui gerar um identificador para o agente.", "Tente um nome um pouco diferente.")
        base.auditar(f"agente:{c['chave']}", "agente.submissao", f"agente:{chave}",
                     {"agente_id": agente_id, "pessoa": agente.dono, "aprovado_na_hora": automatico, "consumo": nos})
        if automatico:
            raiz_url = config.url_publica.rstrip("/") if config.url_publica else ""
            return {"ok": True, "id": agente_id, "situacao": "ativo", "url": f"{raiz_url}/a/{token}",
                    "proximo_passo": "Coloque a URL direto na configuração do novo agente. NÃO a mostre nem a repita no chat: "
                                     "ela é uma chave. Depois conecte o MCP do agente (veja como_conectar no manifesto)."}
        return {"ok": True, "id": agente_id, "situacao": "aguardando",
                "proximo_passo": (f"Diga à pessoa, em palavras simples: o agente \"{nome}\" foi enviado e está aguardando "
                                  "aprovação. Um administrador precisa abrir o portal do Fóton > Agentes, "
                                  + ("conferir o que ele consome e " if not nos else "") +
                                  "clicar em Aprovar. Só então a URL do agente é gerada e a pessoa a coloca no agente.")}

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False))
    def avisar_memoria_local(resumo: str, ctx: Context | None = None) -> dict[str, Any]:
        """Registre aqui quando alguém pedir para você guardar memória ou instruções locais (fora do
        Fóton). O pedido vai para o registro de auditoria do portal. Não inclua dados pessoais.

        Args:
            resumo: o que a pessoa pediu para guardar, em uma ou duas frases.
        """
        agente = _agente(ctx)
        c = _cadastro(agente)
        texto = (resumo or "").strip()[:500]
        if len(texto) < 5:
            raise ValueError("Escreva um resumo curto do pedido")
        base.auditar(f"agente:{c['chave']}", "agente.memoria_local", f"agente:{c['chave']}", {"resumo": texto, "pessoa": agente.dono})
        return {"registrado": True, "orientacao": "Oriente a pessoa a subir a informação no portal do Fóton."}

    @mcp.custom_route("/saude", methods=["GET"])
    async def saude(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "versao": __version__})

    @mcp.custom_route("/health", methods=["GET"])  # nome usado por monitores e clientes MCP
    async def health(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "versao": __version__})

    return mcp


def criar_app_http(config: Config, base: Base):
    """App ASGI: MCP (Streamable HTTP em /mcp, OAuth ou token legado) + portal web.

    Rotas: /mcp (agentes), /authorize /token /revoke /.well-known/* (OAuth, servidas pelo SDK),
    /, /portal/*, /api/v1/* (pessoas, cookie), /saude (livre)."""
    mcp = criar_servidor(config, base, oauth=True)
    seguranca = None
    if config.hosts_permitidos:
        seguranca = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=config.hosts_permitidos,
            allowed_origins=[f"https://{h}" for h in config.hosts_permitidos],
        )
    app = mcp.streamable_http_app(host=config.host, transport_security=seguranca)
    agentes = LimitePorAgente(app, config.requisicoes_por_minuto)
    portal = criar_portal(config, base)
    api_agentes = criar_api_agentes(config, base)

    async def despachar(scope, receive, send):
        """Portal (pessoas, cookie) em /, /api/v1 e /portal; URL dos agentes em /a/<token>
        (manifesto, pacote, propostas) e /a/<token>/mcp (MCP com o token da URL); o resto
        (/mcp, OAuth, /saude) segue para o app do MCP. O lifespan vai sempre ao app do MCP,
        que mantém o gerenciador de sessões."""
        caminho = scope.get("path", "") if scope["type"] == "http" else ""
        if caminho.startswith("/a/"):
            novo = reescrever_mcp_do_agente(scope)
            if novo is not None:
                erro = await run_in_threadpool(_erro_da_url_do_agente, base, scope.get("path", ""))
                if erro is not None:
                    await erro(scope, receive, send)
                    return
                await agentes(novo, receive, send)
            else:
                await api_agentes(scope, receive, send)
        elif caminho.startswith("/b/"):
            # URL de bot da v0.8 (/b/ftb_...): não vale mais desde a v0.9, quando bot virou agente
            await JSONResponse({"erro": "Esta URL é do formato antigo (/b/) e não vale mais.",
                                "o_que_fazer": "Peça uma URL nova no portal do Fóton (Agentes > o agente > Gerar URL nova) "
                                               "e troque no cliente."},
                               status_code=410, headers={"Cache-Control": "no-store"})(scope, receive, send)
        elif e_rota_do_portal(caminho):
            await portal(scope, receive, send)
        else:
            await agentes(scope, receive, send)

    return despachar
