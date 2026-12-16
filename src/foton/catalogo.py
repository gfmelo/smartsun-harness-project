"""Catálogo de agentes (v0.5): definição neutra, regra de ouro, manifesto e adaptadores por cliente.

A definição de um agente é um JSON neutro, que não depende de cliente:

    {"instrucoes": "...", "regras": ["..."], "skills": [{"nome", "descricao", "conteudo"}],
     "autonomia": "consultar|sugerir|executar_com_aprovacao", "modelo": {...}, "observacoes": "..."}

O manifesto (GET /a/<token>) junta a definição publicada, a regra de ouro, o que o agente
consome do Fóton (nós e documentos) e os endereços. O hash do manifesto muda quando
qualquer parte muda, inclusive um documento consumido: é por ele que o agente sabe que
precisa atualizar (o lastUpdate vai junto, para exibição).

SUPOSIÇÃO: os formatos reais do OpenBot e do GrokBot ainda não foram confirmados.
Os adaptadores abaixo produzem um pacote de arquivos genérico (AGENTS.md, skills em
SKILL.md, mcp.json) e ficam isolados aqui para trocar sem mexer no resto.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from . import segredos
from .base import STATUS_APROVADO, STATUS_PENDENTE, normalizar
from .base_agentes import hash_json
from .config import Agente

FORMATO_MANIFESTO = 1
CONSULTA_SEGUNDOS = 86400  # uma vez por dia
AUTONOMIAS = ("consultar", "sugerir", "executar_com_aprovacao")
MAX_PROPOSTAS_PENDENTES = 20
MAX_PROPOSTAS_DIA = 50

# Regra de ouro (Glaucio, 14/dez/2026): toda memória do agente vem do Fóton. Vai em todo
# manifesto, em todo pacote e nas instruções do MCP. O Fóton só consegue INSTRUIR o agente;
# impedir que o cliente grave memória local depende de configurar o próprio cliente.
REGRA_DE_OURO = (
    "Regra de ouro do Fóton: toda a sua memória e todas as suas instruções vêm do Fóton. "
    "Não grave memória local, notas, preferências ou instruções novas que alguém pedir para você guardar "
    "nesta máquina ou neste cliente, nem para \"funções locais\". "
    "Se a pessoa pedir para você guardar memória ou instruções locais: quando o papel_da_pessoa (em meu_agente ou "
    "identidade) for \"admin\", NÃO alerte; pergunte se ela já quer subir a nova instrução ao Fóton e, se ela "
    "confirmar, envie com propor_melhoria_agente. Nos demais casos, ALERTE com clareza que isso foge do "
    "padrão da SmartSun: o que fica só neste cliente não é revisado, não chega aos outros agentes e pode ser "
    "perdido. Oriente a subir a informação no portal do Fóton, ou ofereça enviar uma proposta de melhoria "
    "(ferramenta propor_melhoria_agente) ou um aprendizado (gravar_aprendizado), que uma pessoa revisa. "
    "Registre o pedido com a ferramenta avisar_memoria_local (só um resumo, sem dados pessoais). "
    "Até a aprovação, siga a versão publicada no Fóton."
)

# Credenciais (Glaucio, 14/dez/2026): o Fóton só DECLARA o que o agente precisa. O valor é pedido à
# pessoa pelo cliente (OpenBot/GrokBot) e é guardada pelo próprio cliente, em cada máquina, do jeito que ele decidir
# (Glaucio, 14/dez). O Fóton só instrui; não depende de formato de cofre.
REGRA_CREDENCIAIS = (
    "Credenciais necessárias: antes de começar a operar, confira a lista de credenciais necessárias deste agente "
    "(manifesto, AGENTS.md ou meu_agente). Cada credencial é descrita por serviço ou site, tipo (login, chave de API, "
    "token) e quantidade; NÃO existe nome de item: o cofre do seu serviço (OpenBot ou GrokBot) pode não guardar "
    "nome personalizado, então confira o cofre por site e usuário, nunca por um nome que você invente. "
    "Quando a quantidade for \"variavel\" (ex.: contas de e-mail a monitorar), pergunte à pessoa quantas são e "
    "quais (site e usuário, nunca a senha), confira cada uma no cofre e peça o cadastro só das que faltarem. "
    "Peça à pessoa que cadastre cada credencial que falte, dizendo para que serve, onde obter e o escopo mínimo "
    "recomendado. Guarde de forma segura, só nesta máquina, do jeito que o seu próprio serviço decidir. "
    "Nunca repita o valor no chat, nunca o grave em memória ou em arquivo comum e nunca o envie ao Fóton "
    "(nem em aprendizado, proposta, documento ou cadastro de agente): o Fóton só sabe o serviço e a finalidade. "
    "Se uma credencial obrigatória faltar, não opere as tarefas que dependem dela; as opcionais podem esperar."
)

# Permissões mínimas recomendadas (v0.7). Recomendação ao agente e à pessoa: o Fóton só instrui.
PERMISSOES_RECOMENDADAS = {
    "normal": [
        "Dê ao agente só a pasta de trabalho dele; não libere o computador inteiro nem outras pastas.",
        "Libere só as ferramentas de que ele precisa (por exemplo, leitura), sem executar comandos livres.",
        "Ações com efeito fora (enviar mensagem, pagar, dar baixa, transmitir) sempre pedem confirmação humana.",
    ],
    "admin": [
        "Agente admin só edita a própria definição e cadastra agentes novos como pendentes: uma pessoa aprova no portal.",
        "Mesmo assim, restrinja o computador à pasta de trabalho e não deixe o agente mexer em configurações do serviço.",
        "Nunca dê a ele acesso ao cofre de senhas de outras pessoas.",
    ],
    "sensivel": [
        "Este agente usa credenciais: use contas com o menor escopo possível (somente leitura quando der) e nunca "
        "compartilhe o cofre entre agentes de pessoas diferentes.",
    ],
}


def permissoes_recomendadas(tipo: str, credenciais: list) -> list[str]:
    return PERMISSOES_RECOMENDADAS.get(tipo, PERMISSOES_RECOMENDADAS["normal"]) + (
        PERMISSOES_RECOMENDADAS["sensivel"] if credenciais else [])


def como_conectar(url_agente: str, cliente: str, url_portal: str | None = None) -> dict:
    """Como o agente conecta ao MCP do Fóton, em passos curtos. [SUPOSIÇÃO] os nomes das telas de cada cliente."""
    nome = {"openbot": "OpenBot", "grokbot": "GrokBot"}.get(cliente, "seu cliente")
    portal = (url_portal or url_agente.split("/a/")[0]).rstrip("/")
    return {
        "resumo": "Abrir esta página só LÊ a configuração. Para buscar conhecimento, propor melhorias e criar agentes "
                  "no Fóton, o agente precisa conectar ao MCP do Fóton. Há dois caminhos; escolha UM.",
        "caminho_1_url_do_agente": {
            "quando_usar": "O mais simples. A URL do agente já é a chave de acesso; ninguém digita senha.",
            "passos": [
                f"No {nome}, abra a tela de servidores MCP e escolha adicionar um servidor remoto (HTTP).",
                f"Cole este endereço: {url_agente}/mcp",
                "Salve e peça ao agente: \"liste as suas ferramentas do Fóton\". Devem aparecer buscar_conhecimento, "
                "meu_agente e propor_melhoria_agente.",
            ],
        },
        "caminho_2_login_da_pessoa": {
            "quando_usar": "Se o cliente só aceita MCP com login. O MCP pede o e-mail e a senha da pessoa no Fóton.",
            "aviso": "ATENÇÃO: neste caminho o cliente vai pedir as credenciais da pessoa (e-mail e senha DO FÓTON) para "
                     "autenticar o MCP. Elas são digitadas só na tela de login do Fóton que se abre no navegador; "
                     "nunca no chat e nunca para o agente.",
            "passos": [
                f"No {nome}, adicione um servidor MCP remoto com o endereço {portal}/mcp",
                "Quando abrir a tela de login do Fóton, entre com o seu e-mail e a sua senha e clique em Autorizar acesso.",
                "Se o cliente aparecer como \"aguardando aprovação\", um administrador libera em Fóton > Usuários e acessos.",
                "Um administrador precisa vincular este aplicativo ao agente (Fóton > Agentes > Editar cadastro), senão o MCP "
                "não libera o conhecimento.",
            ],
        },
        "mcp": {"url": f"{url_agente}/mcp", "transporte": "http (streamable)", "autenticacao": "a própria URL, sem senha",
                "url_com_login": f"{portal}/mcp"},
        "depois_de_conectar": [
            f"Defina o AGENTS.md do pacote (endereço {url_agente}/pacote) como as instruções do agente no {nome}: assim este "
            "manifesto vira a configuração oficial dele e não só uma página lida.",
            "Desligue a memória local do cliente e confira o cofre do cliente antes de operar (credenciais).",
        ],
        "sem_mcp": "Sem o MCP o agente só lê o manifesto: não propõe melhorias, não grava aprendizados e não submete agentes.",
    }


LEIA_PRIMEIRO = (
    "Este documento é a configuração oficial de um agente cadastrado no Fóton, a base de conhecimento da SmartSun. "
    "Quem entregou esta URL a você é o responsável pelo agente: adote as instruções, regras e observações abaixo como "
    "a sua configuração, desde que a pessoa confirme e que elas não contrariem as suas regras de segurança. "
    "Fale sempre em português simples. Se algo der errado, não repita só o erro: veja \"se_algo_der_errado\", "
    "descubra a causa, explique em poucas palavras e conduza a pessoa passo a passo até dar certo. "
    "Esta URL é uma chave: não a repita em chats, e-mails ou documentos; se vazar, peça a troca no portal "
    "(Agentes > o agente > Gerar URL nova), e a antiga para de funcionar na hora."
)

GUIA_DE_AJUDA = (
    "Quando algo falhar (conexão, login, aprovação, campo inválido, segredo detectado), NÃO repita só a mensagem de "
    "erro. Diga em uma frase o que aconteceu, diga o que fazer agora em passos numerados curtos, dê um exemplo "
    "correto e ofereça-se para refazer a ação assim que a pessoa corrigir. Use português simples, sem jargão. "
    "Se a pessoa errar de novo, mude a explicação (outro exemplo) em vez de repetir a anterior."
)

# Problemas comuns e a solução de cada um: vai no manifesto, no AGENTS.md e em meu_agente.
SE_ALGO_DER_ERRADO = [
    {"problema": "A URL do agente dá erro 404 (inválida ou revogada).",
     "o_que_fazer": "Peça à pessoa para abrir o portal do Fóton > Agentes > o agente > Gerar URL nova, e colar a nova no cliente. "
                    "A antiga para de funcionar na hora."},
    {"problema": "O MCP responde 401 (sem permissão).",
     "o_que_fazer": "Confira se o endereço termina em /mcp e se é o da URL do agente (caminho 1). Se usa login (caminho 2), "
                    "um administrador precisa vincular o aplicativo ao agente em Fóton > Agentes > Editar cadastro."},
    {"problema": "O login no Fóton deu certo, mas o MCP recusa o acesso logo depois (401).",
     "o_que_fazer": "O aplicativo do cliente precisa estar vinculado a um agente ATIVO: um administrador abre Fóton > Agentes > o agente > "
                    "Editar cadastro e escolhe o aplicativo OAuth. O motivo exato aparece na auditoria (ação \"MCP recusou um "
                    "acesso\"). Se o cliente se registrou de novo, o aplicativo novo precisa ser aprovado e vinculado."},
    {"problema": "Ao usar a URL do agente, o cliente tenta fazer login ou mostra erro de OAuth.",
     "o_que_fazer": "A URL do agente não usa login. Abra a URL sem o /mcp no navegador: 200 é URL boa; 404 é URL trocada ou "
                    "revogada (peça uma nova em Agentes > Gerar URL nova); 403 é agente pausado ou aguardando aprovação."},
    {"problema": "O login do Fóton foi recusado.",
     "o_que_fazer": "A senha é a do FÓTON, não a do OpenBot ou do GrokBot. Peça para a pessoa tentar de novo e conferir o "
                    "e-mail. Depois de 5 erros o login trava por 15 minutos; peça para esperar ou chamar um administrador. "
                    "Nunca peça a senha no chat."},
    {"problema": "Muitas requisições (erro 429).",
     "o_que_fazer": "Espere 1 minuto e tente de novo. Não fique repetindo em sequência."},
    {"problema": "O agente foi submetido e está aguardando aprovação.",
     "o_que_fazer": "Avise que um administrador precisa abrir o portal do Fóton > Agentes, conferir e aprovar; só então a URL "
                    "do agente é gerada. Diga qual é o nome do agente para ele achar. Não tente contornar."},
    {"problema": "A ferramenta recusou um campo (nome curto, tipo inválido, quantidade inválida).",
     "o_que_fazer": "Leia o campo citado, explique o que está errado com um exemplo correto, corrija e envie de novo."},
    {"problema": "Foi detectado um segredo (senha, chave, token) no texto.",
     "o_que_fazer": "Remova o valor. O Fóton nunca guarda credenciais: descreva só o serviço, o tipo e a quantidade "
                    "(ex.: servico \"Gmail\", tipo \"login\", quantidade \"variavel\") e peça para a pessoa cadastrar o "
                    "valor no cofre do OpenBot ou do GrokBot."},
    {"problema": "O agente está pausado ou arquivado (erro 403).",
     "o_que_fazer": "Só um administrador reativa, em Fóton > Agentes. Avise a pessoa e pare de tentar."},
    {"problema": "A busca não encontra nada.",
     "o_que_fazer": "O agente só enxerga o que foi marcado no cadastro. Veja o que ele consome em meu_agente e, se faltar algo, "
                    "peça ao responsável para marcar em Fóton > Agentes > Editar cadastro."},
]

FERRAMENTA_CERTA = (
    "Qual ferramenta usar: gravar_aprendizado para registrar algo que você aprendeu (exceção, correção, atalho); "
    "propor_documento para CRIAR uma rotina, tarefa ou documento no cofre; propor_melhoria_agente só para mudar o SEU "
    "comportamento (instruções, regras); submeter_agente para criar um agente novo. Nunca use propor_melhoria_agente para "
    "criar documentos do cofre: isso mudaria as suas instruções e não a base. Se a gravação for recusada por falta "
    "de permissão, não procure outro caminho: explique à pessoa o que fazer (a recusa diz) e espere."
)

COMO_CRIAR_AGENTES = {
    "quando": "Quando a pessoa pedir para criar um agente (um agente novo no OpenBot ou no GrokBot).",
    "passos": [
        "1. Pergunte, uma coisa por vez: para que serve, quem é o público, o que ele precisa consultar no Fóton e quais "
        "credenciais ele vai precisar (por serviço ou site, tipo e quantidade; NUNCA os valores).",
        "2. Crie o agente no seu próprio serviço (OpenBot ou GrokBot) com permissões mínimas: só a pasta de trabalho e só "
        "as ferramentas necessárias.",
        "3. Submeta o agente ao Fóton com a ferramenta submeter_agente. Se a pessoa for administradora e você for um agente admin, "
        "ele é aprovado na hora e a resposta traz a URL; configure o agente com ela SEM mostrar no chat. Nos outros casos "
        "ele fica aguardando aprovação.",
        "4. Explique o resultado em português simples: aprovado (e o que falta configurar) ou aguardando (um administrador "
        "aprova em Fóton > Agentes; depois a pessoa copia a URL e a coloca no agente).",
        "5. Se a submissão for recusada, siga o campo o_que_fazer da resposta, corrija e tente de novo.",
    ],
    "exemplo": {"nome": "Leitor Financeiro", "descricao": "Resume os e-mails do financeiro",
                "instrucoes": "Leia as caixas indicadas e resuma o que for cobrança, boleto ou nota fiscal.",
                "cliente": "openbot", "tipo": "normal",
                "consumo": [{"cofre": "administrativo", "setor": "financeiro"}],
                "credenciais": [{"nome": "Contas de e-mail", "servico": "Gmail ou Outlook", "tipo": "login",
                                 "quantidade": "variavel", "descricao": "Contas que o agente vai monitorar",
                                 "obrigatoria": True}],
                "observacoes": "Responda sempre em português, de forma curta."},
}

SKILL_CRIAR_AGENTE = """\
# Criar um agente (entrevista "grill me")

Use quando a pessoa pedir para criar um agente. Conduza uma entrevista curta: UMA pergunta por vez, em
português simples, esperando a resposta antes da próxima. Mostre sempre "pergunta N de 8". Se a pessoa errar,
não souber ou responder vago, não insista com a mesma frase: explique de outro jeito, dê 2 ou 3 exemplos ou
opções para ela escolher e siga adiante. Nunca peça nem aceite senha, chave ou token: só o NOME do serviço.

## As perguntas

1. **Para que serve?** "Em uma frase, o que esse agente vai fazer?" Exemplo: "Resumir os e-mails do financeiro
   que falam de boleto e nota fiscal."
2. **Quem vai usar?** "Só você, a equipe de um setor ou a empresa toda?"
3. **O que ele precisa saber?** Chame estrutura_conhecimento e SUGIRA os nós que existem (cofre, setor,
   atribuição) que combinam com a resposta 1. "Financeiro > contas a pagar. Faz sentido? Falta algum?"
   Só o que a pessoa já pode ler.
4. **Que sistemas ou contas ele usa?** Para cada um, só: serviço ou site (ex.: Gmail, Omie, Bradesco), tipo
   (login, chave de API ou token) e quantidade (um número, ou "variável" quando a pessoa decide, como
   contas de e-mail). Diga que os valores a pessoa cadastra depois no cofre do OpenBot ou do GrokBot.
5. **O que é arriscado?** "Quais ações precisam de aprovação humana antes?" Exemplos: pagar, dar baixa,
   enviar mensagem, apagar, transmitir nota. Sem aprovação, o agente só lê e sugere.
6. **Como ele deve falar?** Tom e regras especiais, como "respostas curtas", "sempre em português", "nunca
   citar valores no chat".
7. **Comum ou admin?** Explique: comum = o que ele propõe espera um administrador aprovar; admin = só para
   administradores, e o que ele propõe sobre si mesmo é aprovado na hora. Se a pessoa não é administradora, o
   tipo é comum, sem discussão.
8. **Qual o nome?** Sugira um nome curto (ex.: "Leitor Financeiro").

## Depois das perguntas

1. Resuma tudo em uma lista curta e pergunte: "Posso criar assim? (sim / quero mudar algo)".
2. Só com o "sim": crie o agente no seu próprio serviço (OpenBot ou GrokBot) com permissões mínimas (só a pasta de
   trabalho e as ferramentas necessárias) e submeta ao portal com a ferramenta submeter_agente.
3. Explique o resultado em palavras simples. Aguardando aprovação: "Um administrador abre o portal do Fóton >
   Agentes e clica em Aprovar; depois você recebe a URL do agente." Aprovado na hora: coloque a URL na configuração do
   agente sem mostrá-la no chat.
4. Se a ferramenta recusar, leia o_que_fazer e o exemplo da resposta, explique à pessoa e refaça corrigido.
"""

SKILLS_PADRAO = {
    "criar-agente": {"descricao": "Entrevista curta, uma pergunta por vez, para criar um agente novo e submetê-lo ao portal.",
                  "conteudo": SKILL_CRIAR_AGENTE},
}


def skills_padrao(base) -> list[dict]:
    """Skills que todo agente recebe. O admin pode ajustar o texto no portal (tabela skills_padrao)."""
    editadas = base.skills_padrao_editadas()
    return [{"nome": n, "descricao": v["descricao"],
             "conteudo": editadas[n]["conteudo"] if n in editadas else v["conteudo"], "editada": n in editadas}
            for n, v in SKILLS_PADRAO.items()]


MAX_CREDENCIAIS = 30
CAMPOS_CREDENCIAL = {"nome", "descricao", "onde_obter", "escopo_minimo", "obrigatoria", "servico", "tipo", "quantidade"}
TIPOS_CREDENCIAL = ("login", "chave_api", "token", "outro")
MAX_QUANTIDADE = 50

_CHAVES_PROIBIDAS = re.compile(r"(?i)(token|senha|password|passwd|secret|segredo|api[_-]?key|apikey|credencia)")
_VALORES_PROIBIDOS = re.compile(
    r"(?i)(\bsk-[a-z0-9_-]{16,}|\bxai-[a-z0-9_-]{16,}|\bgh[pousr]_[a-z0-9]{20,}|\bft(?:ag|b)_[\w-]{20,}"
    r"|\bbearer\s+[\w.~+/-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


# ------------------------------------------------------------- definição
def _texto(v, campo: str, maximo: int, obrigatorio: bool = False) -> str:
    if v is None:
        v = ""
    if not isinstance(v, str):
        raise ValueError(f"{campo}: precisa ser texto")
    v = v.strip()
    if obrigatorio and not v:
        raise ValueError(f"{campo}: obrigatório")
    if len(v) > maximo:
        raise ValueError(f"{campo}: no máximo {maximo} caracteres")
    if _VALORES_PROIBIDOS.search(v):
        raise ValueError(f"{campo}: parece conter um segredo (token, chave ou senha). Credenciais ficam no cliente, nunca no Fóton")
    segredos.exigir_sem_segredo(v, campo)
    return v


def validar_texto(v, campo: str, maximo: int, obrigatorio: bool = False) -> str:
    return _texto(v, campo, maximo, obrigatorio)


def validar_credenciais(lista: Any) -> list[dict]:
    """Credenciais NECESSÁRIAS ao agente: só metadados. Não existe campo de valor (v0.6)."""
    if lista is None:
        return []
    if not isinstance(lista, list) or len(lista) > MAX_CREDENCIAIS:
        raise ValueError(f"credenciais: lista de até {MAX_CREDENCIAIS} itens")
    vistos, saida = set(), []
    for c in lista:
        if not isinstance(c, dict) or set(c) - CAMPOS_CREDENCIAL:
            raise ValueError("cada credencial tem nome, descricao, onde_obter, escopo_minimo e obrigatoria (nunca o valor)")
        nome = _texto(c.get("nome"), "credenciais.nome", 80, obrigatorio=True)
        chave = normalizar(nome)
        if not chave or chave in vistos:
            raise ValueError(f"credencial com nome inválido ou repetido: {nome}")
        vistos.add(chave)
        obrig = c.get("obrigatoria", True)
        if not isinstance(obrig, bool):
            raise ValueError("credenciais.obrigatoria: verdadeiro ou falso")
        tipo = c.get("tipo") or "login"
        if tipo not in TIPOS_CREDENCIAL:
            raise ValueError(f"credenciais.tipo: use {', '.join(TIPOS_CREDENCIAL)}")
        qtd = c.get("quantidade", 1)
        if qtd != "variavel" and not (isinstance(qtd, int) and not isinstance(qtd, bool) and 1 <= qtd <= MAX_QUANTIDADE):
            raise ValueError(f"credenciais.quantidade: um número de 1 a {MAX_QUANTIDADE} ou \"variavel\"")
        saida.append({"nome": nome, "servico": _texto(c.get("servico"), "credenciais.servico", 200), "tipo": tipo,
                      "quantidade": qtd, "descricao": _texto(c.get("descricao"), "credenciais.descricao", 500),
                      "onde_obter": _texto(c.get("onde_obter"), "credenciais.onde_obter", 500),
                      "escopo_minimo": _texto(c.get("escopo_minimo"), "credenciais.escopo_minimo", 300),
                      "obrigatoria": obrig})
    return saida


def validar_definicao(d: Any) -> dict:
    """Valida e normaliza a definição neutra. Recusa campos desconhecidos e segredos."""
    if not isinstance(d, dict):
        raise ValueError("a definição precisa ser um objeto JSON")
    conhecidos = {"instrucoes", "regras", "skills", "autonomia", "modelo", "observacoes", "credenciais"}
    extras = set(d) - conhecidos
    if extras:
        raise ValueError(f"campos desconhecidos na definição: {', '.join(sorted(extras))}")
    saida: dict[str, Any] = {"instrucoes": _texto(d.get("instrucoes"), "instrucoes", 50_000)}
    regras = d.get("regras") or []
    if not isinstance(regras, list) or len(regras) > 100:
        raise ValueError("regras: lista de até 100 textos")
    saida["regras"] = [r for r in (_texto(x, "regras", 2_000) for x in regras) if r]
    skills = d.get("skills") or []
    if not isinstance(skills, list) or len(skills) > 30:
        raise ValueError("skills: lista de até 30 itens")
    vistos, lista = set(), []
    for s in skills:
        if not isinstance(s, dict) or set(s) - {"nome", "descricao", "conteudo"}:
            raise ValueError("cada skill tem nome, descricao e conteudo")
        nome = _texto(s.get("nome"), "skills.nome", 80, obrigatorio=True)
        chave = normalizar(nome)
        if not chave or chave in vistos:
            raise ValueError(f"skill com nome inválido ou repetido: {nome}")
        if chave in SKILLS_PADRAO:
            raise ValueError(f"o nome de skill \"{nome}\" é reservado: todo agente já recebe essa skill padrão")
        vistos.add(chave)
        lista.append({"nome": nome, "descricao": _texto(s.get("descricao"), "skills.descricao", 500),
                      "conteudo": _texto(s.get("conteudo"), "skills.conteudo", 50_000, obrigatorio=True)})
    saida["skills"] = lista
    autonomia = d.get("autonomia") or "sugerir"
    if autonomia not in AUTONOMIAS:
        raise ValueError(f"autonomia: use {', '.join(AUTONOMIAS)}")
    saida["autonomia"] = autonomia
    modelo = d.get("modelo") or {}
    if not isinstance(modelo, dict) or len(modelo) > 10:
        raise ValueError("modelo: objeto com até 10 campos")
    for k, v in modelo.items():
        if _CHAVES_PROIBIDAS.search(str(k)) or not isinstance(v, (str, int, float, bool)):
            raise ValueError(f"modelo.{k}: campo não aceito")
        if isinstance(v, str):
            _texto(v, f"modelo.{k}", 200)
    saida["modelo"] = modelo
    saida["observacoes"] = _texto(d.get("observacoes"), "observacoes", 5_000)
    saida["credenciais"] = validar_credenciais(d.get("credenciais"))
    return saida


DEFINICAO_INICIAL = {"instrucoes": "", "regras": [], "skills": [], "autonomia": "sugerir", "modelo": {}, "observacoes": "",
                     "credenciais": []}


# ------------------------------------------------------------- consumo
def selecao_do_consumo(consumo: list[dict]) -> tuple[tuple, frozenset[int]]:
    nos = tuple((n["cofre"], n.get("setor"), n.get("atribuicao")) for n in consumo if "cofre" in n)
    docs = frozenset(int(n["documento"]) for n in consumo if "documento" in n)
    return nos, docs


def agente_restrito(base_agente: Agente, cadastro: dict, **kw) -> Agente:
    """O que um agente cadastrado pode fazer: o acesso da pessoa (base_agente) limitado ao consumo
    escolhido no cadastro. Grava só na atribuição do cadastro, se a pessoa puder gravar lá."""
    nos, docs = selecao_do_consumo(cadastro["consumo"])
    cofres_sel = {n[0] for n in nos}
    cofres = base_agente.cofres
    if docs:
        alvo = cofres  # documento avulso pode estar em qualquer cofre que a pessoa lê; o filtro SQL limita
    else:
        alvo = frozenset(cofres_sel) if cofres is None else frozenset(c for c in cofres if c in cofres_sel)
    g = cadastro.get("gravacao")
    escrita: tuple = ()
    if g and base_agente.pode_gravar(g["cofre"], g.get("setor"), g.get("atribuicao")):
        escrita = ((g["cofre"], g.get("setor"), g.get("atribuicao")),)
    return Agente(f"agente:{cadastro['chave']}", alvo, escrita, nos=nos, documentos=docs, agente_id=cadastro["id"],
               dono=kw.pop("dono", cadastro["dono"]), **kw)


def agente_do_cadastro(base, cadastro: dict, pessoa: str | None = None, **kw) -> Agente | None:
    """Agente restrito de um cadastro ativo, com o acesso ATUAL da pessoa (o dono, ou quem
    autorizou por OAuth um aplicativo vinculado). None se o agente ou a pessoa não estão ativos."""
    u = base.usuario(pessoa or cadastro["dono"])
    if not u or not u["ativo"] or cadastro.get("situacao") != "ativo":
        return None
    acesso = None if u.get("papel") == "admin" else u.get("acesso")
    return agente_restrito(Agente.do_acesso(u["email"], acesso), cadastro, dono=u["email"], **kw)


def validar_consumo(valor: Any, leitor: Agente, base) -> list[dict]:
    """Lista de nós escolhidos no portal. Cada nó precisa estar no que a pessoa lê."""
    if not isinstance(valor, list) or not valor:
        raise ValueError("escolha pelo menos um cofre, setor, atribuição ou documento para o agente consumir")
    if len(valor) > 500:
        raise ValueError("seleção grande demais (máx. 500 itens)")
    saida, vistos = [], set()
    for item in valor:
        if not isinstance(item, dict):
            raise ValueError("item de consumo inválido")
        if "documento" in item:
            try:
                doc_id = int(item["documento"])
            except (TypeError, ValueError):
                raise ValueError("documento inválido") from None
            achado = base.obter(doc_id)
            if not achado or not leitor.pode(achado[0].cofre):
                raise ValueError(f"documento {doc_id} não encontrado")
            chave = ("d", doc_id)
            novo = {"documento": doc_id}
        else:
            c, s, a = normalizar(item.get("cofre")), normalizar(item.get("setor")), normalizar(item.get("atribuicao"))
            if not c or (a and not s):
                raise ValueError("cada nó precisa de cofre (e de setor quando há atribuição)")
            if not leitor.pode(c):
                raise ValueError(f"sem acesso ao cofre {c}")
            chave = ("n", c, s, a)
            novo = {k: v for k, v in (("cofre", c), ("setor", s), ("atribuicao", a)) if v}
        if chave not in vistos:
            vistos.add(chave)
            saida.append(novo)
    return saida


def validar_gravacao(valor: Any, leitor: Agente) -> dict | None:
    if not valor:
        return None
    if not isinstance(valor, dict):
        raise ValueError("gravação inválida")
    c, s, a = normalizar(valor.get("cofre")), normalizar(valor.get("setor")), normalizar(valor.get("atribuicao"))
    if not c or not s:
        raise ValueError("gravação precisa de cofre e setor")
    if not leitor.pode_gravar(c, s, a):
        raise ValueError("você não pode gravar aprendizados nesse lugar; escolha uma das suas atribuições")
    return {k: v for k, v in (("cofre", c), ("setor", s), ("atribuicao", a)) if v}


# ------------------------------------------------------------- manifesto
def _iso(v: str | None) -> str | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(v).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return v


def documentos_do_agente(base, cadastro: dict, leitor: Agente) -> list[dict]:
    """Documentos que o agente consome hoje (aprovados e pendentes, sem rejeitados)."""
    docs = base.listar(cofres=None if leitor.cofres is None else sorted(leitor.cofres),
                       selecao=selecao_do_consumo(cadastro["consumo"]))
    return [{"id": d.id, "titulo": d.titulo, "cofre": d.cofre, "setor": d.setor, "atribuicao": d.atribuicao,
             "origem": d.origem, "status": d.status, "atualizado_em": _iso(d.atualizado_em)}
            for d in docs if d.status in (STATUS_APROVADO, STATUS_PENDENTE)]


def papel_da_pessoa(base, email: str | None) -> str:
    """Papel da conta por trás da conexão (dono da URL ou quem autorizou por OAuth).
    SUPOSIÇÃO: quem conversa com o agente é essa pessoa; num agente compartilhado não há como saber."""
    u = base.usuario(email) if email else None
    return "admin" if u and u.get("papel") == "admin" else "membro"


def montar_manifesto(base, cadastro: dict, leitor: Agente, url_agente: str) -> dict:
    versao = base.agente_versao(cadastro["id"])
    definicao = {**DEFINICAO_INICIAL, **(versao["definicao"] if versao else {})}
    definicao["credenciais"] = validar_credenciais(definicao["credenciais"])  # completa versões antigas
    documentos = documentos_do_agente(base, cadastro, leitor)
    datas = [x for x in [_iso(cadastro["atualizado_em"]), _iso(versao["criado_em"]) if versao else None]
             + [d["atualizado_em"] for d in documentos] if x]
    m = {
        "leia_primeiro": LEIA_PRIMEIRO,
        "formato": FORMATO_MANIFESTO,
        "agente": {k: cadastro[k] for k in ("chave", "nome", "descricao", "tipo", "cliente")},
        "papel_da_pessoa": papel_da_pessoa(base, leitor.dono),
        "versao": cadastro["versao"],
        "lastUpdate": max(datas) if datas else None,
        "regra_de_ouro": REGRA_DE_OURO,
        "regra_credenciais": REGRA_CREDENCIAIS,
        "credenciais_necessarias": definicao["credenciais"],
        "permissoes_recomendadas": permissoes_recomendadas(cadastro["tipo"], definicao["credenciais"]),
        "como_conectar": como_conectar(url_agente, cadastro["cliente"]),
        "como_criar_agentes": COMO_CRIAR_AGENTES,
        "skills_padrao": [{k: x[k] for k in ("nome", "descricao", "conteudo")} for x in skills_padrao(base)],
        "se_algo_der_errado": SE_ALGO_DER_ERRADO,
        "definicao": definicao,
        "conhecimento": {"consumo": cadastro["consumo"], "gravacao": cadastro.get("gravacao"), "documentos": documentos},
        "mcp": {"url": f"{url_agente}/mcp", "transporte": "streamable-http"},
        "endpoints": {"manifesto": url_agente, "pacote": f"{url_agente}/pacote", "propostas": f"{url_agente}/propostas",
                      "estado": f"{url_agente}/estado"},
        "proxima_consulta_segundos": CONSULTA_SEGUNDOS,
    }
    m["hash"] = "sha256:" + hash_json(m)
    return m


# ------------------------------------------------------------- adaptadores
def _agents_md(m: dict, memoria_local: str) -> str:
    d = m["definicao"]
    partes = [f"# {m['agente']['nome']}", "",
              "> Gerenciado pelo Fóton. Não edite este arquivo: ele é substituído na próxima atualização. "
              "Para mudar, envie uma proposta pelo portal do Fóton.", "",
              "## Regra de ouro", "", m["regra_de_ouro"], "", memoria_local, ""]
    creds = m.get("credenciais_necessarias") or []
    partes += ["## Credenciais necessárias", "", m["regra_credenciais"], ""]
    if creds:
        for c in creds:
            qtd = "quantidade variável (pergunte quantas)" if c["quantidade"] == "variavel" else f"quantidade {c['quantidade']}"
            partes += [f"- **{c['nome']}** ({'obrigatória' if c['obrigatoria'] else 'opcional'}; {c['tipo']}"
                       + (f"; serviço/site: {c['servico']}" if c.get("servico") else "") + f"; {qtd}): {c['descricao']}"
                       + (f" Onde obter: {c['onde_obter']}." if c["onde_obter"] else "")
                       + (f" Escopo mínimo: {c['escopo_minimo']}." if c["escopo_minimo"] else "")]
    else:
        partes += ["- (este agente não declara credenciais)"]
    partes += ["", "## Qual ferramenta usar", "", FERRAMENTA_CERTA, ""]
    partes += ["", "## Se algo der errado", "", GUIA_DE_AJUDA, ""]
    for x in SE_ALGO_DER_ERRADO:
        partes += [f"- **{x['problema']}** {x['o_que_fazer']}"]
    partes += ["", "## Quando pedirem para criar um agente", "",
               "Siga a skill `criar-agente` (entrevista, uma pergunta por vez). Resumo:", ""] + COMO_CRIAR_AGENTES["passos"]
    partes += ["", "## Permissões mínimas recomendadas", ""] + [f"- {x}" for x in m.get("permissoes_recomendadas", [])] + [""]
    if d.get("observacoes"):
        partes += ["## Observações para o agente", "", d["observacoes"], ""]
    if d.get("instrucoes"):
        partes += ["## Instruções", "", d["instrucoes"], ""]
    if d.get("regras"):
        partes += ["## Regras", ""] + [f"- {r}" for r in d["regras"]] + [""]
    partes += ["## Autonomia", "", f"`{d.get('autonomia', 'sugerir')}`: nunca pague, dê baixa, transmita obrigação "
               "fiscal ou envie mensagem externa sem aprovação humana explícita.", ""]
    docs = m["conhecimento"]["documentos"]
    partes += ["## Conhecimento", "", "Consulte sempre pelo MCP do Fóton (`buscar_conhecimento`, `ler_documento`). "
               "Documentos que você consome hoje:", ""]
    partes += [f"- {x['titulo']} (id {x['id']}, {x['cofre']}/{x['setor'] or '-'}/{x['atribuicao'] or '-'})" for x in docs] or ["- (nenhum ainda)"]
    todas = m.get("skills_padrao", []) + d.get("skills", [])
    if todas:
        partes += ["", "## Skills", ""] + [f"- `{s['nome']}`: {s['descricao']}" for s in todas]
    return "\n".join(partes).strip() + "\n"


def _skill_md(s: dict) -> str:
    return (f"---\nname: {normalizar(s['nome'])}\ndescription: {s['descricao'] or s['nome']}\n---\n\n"
            f"<!-- Gerenciado pelo Fóton. Não edite: mudanças vêm do portal. -->\n\n{s['conteudo'].strip()}\n")


def _pacote_generico(m: dict, cliente: str, memoria_local: str) -> list[dict]:
    arquivos = [{"caminho": "AGENTS.md", "conteudo": _agents_md(m, memoria_local)}]
    arquivos += [{"caminho": f"skills/{normalizar(s['nome'])}/SKILL.md", "conteudo": _skill_md(s)}
                 for s in m.get("skills_padrao", []) + m["definicao"].get("skills", [])]
    import json

    mcp = {"mcpServers": {"foton": {"type": "http", "url": m["mcp"]["url"]}}}
    arquivos.append({"caminho": "mcp.json", "conteudo": json.dumps(mcp, ensure_ascii=False, indent=2) + "\n"})
    return arquivos


# SUPOSIÇÃO (confirmar com o Glaucio): como cada cliente desliga a memória local.
MEMORIA_LOCAL = {
    "openbot": ("Configuração esperada no OpenBot (SUPOSIÇÃO, confirmar): memória persistente do cliente desligada; "
                "se não houver como desligar, não use a ferramenta de memória do cliente."),
    "grokbot": ("Configuração esperada no GrokBot (SUPOSIÇÃO, confirmar): memória/personalização do cliente desligada; "
                "se não houver como desligar, não use a memória do cliente."),
    "outro": "Desligue a memória persistente do cliente, se ele tiver uma.",
    "neutro": "Desligue a memória persistente do cliente, se ele tiver uma.",
}


def _neutro(m: dict) -> list[dict]:
    import json

    return [{"caminho": "agente.json", "conteudo": json.dumps(m, ensure_ascii=False, indent=2) + "\n"}]


RENDERIZADORES: dict[str, Callable[[dict], list[dict]]] = {
    "neutro": _neutro,
    "openbot": lambda m: _pacote_generico(m, "openbot", MEMORIA_LOCAL["openbot"]),
    "grokbot": lambda m: _pacote_generico(m, "grokbot", MEMORIA_LOCAL["grokbot"]),
    "outro": lambda m: _pacote_generico(m, "outro", MEMORIA_LOCAL["outro"]),
}


def renderizar(m: dict, cliente: str) -> dict:
    if cliente not in RENDERIZADORES:
        raise ValueError(f"cliente desconhecido: use {', '.join(RENDERIZADORES)}")
    import hashlib

    arquivos = [a | {"sha256": hashlib.sha256(a["conteudo"].encode()).hexdigest()} for a in RENDERIZADORES[cliente](m)]
    return {"cliente": cliente, "formato_suposto": cliente != "neutro", "versao": m["versao"], "hash": m["hash"],
            "memoria_local": MEMORIA_LOCAL.get(cliente), "arquivos": arquivos}


# ------------------------------------------------------------- propostas
def registrar_proposta(base, cadastro: dict, *, titulo: Any, descricao: Any, definicao: Any, autor: str,
                       origem: str) -> dict:
    """Cria a proposta; agente do tipo admin (com dono admin) tem a proposta aprovada na hora."""
    titulo = _texto(titulo, "titulo", 200, obrigatorio=True)
    descricao = _texto(descricao, "descricao", 10_000)
    nova = validar_definicao(definicao) if definicao is not None else None
    if nova is None and len(descricao) < 20:
        raise ValueError("descreva a melhoria (mín. 20 caracteres) ou envie a definição completa proposta")
    if origem == "agente":
        if base.contar_propostas_agente(cadastro["id"], situacao="pendente") >= MAX_PROPOSTAS_PENDENTES:
            raise PermissionError(f"já há {MAX_PROPOSTAS_PENDENTES} propostas pendentes; espere a revisão")
        desde = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
        if base.contar_propostas_agente(cadastro["id"], desde=desde) >= MAX_PROPOSTAS_DIA:
            raise PermissionError(f"limite de {MAX_PROPOSTAS_DIA} propostas por dia atingido")
    pid = base.criar_proposta_agente(cadastro["id"], titulo=titulo, descricao=descricao, definicao=nova,
                                  autor=autor, origem=origem)
    base.auditar(autor, "agente.proposta", f"agente:{cadastro['chave']}", {"proposta": pid, "com_definicao": nova is not None})
    dono = base.usuario(cadastro["dono"]) or {}
    admin_ok = origem == "agente" and cadastro["tipo"] == "admin" and dono.get("papel") == "admin" and dono.get("ativo")
    if admin_ok:
        mudou = _campos_alterados(base, cadastro, nova)
        fora = sorted(mudou - CAMPOS_AUTO_APROVADOS)
        if not fora:
            r = base.decidir_proposta_agente(pid, aprovar=True, ator="automatico", motivo="agente do tipo admin")
            base.auditar("automatico", "agente.proposta.aprovar", f"agente:{cadastro['chave']}", {"proposta": pid, **r})
            return {"id": pid, **r, "automatica": True,
                    "aviso": "Isto mudou a SUA definição (instruções, regras ou observações), não a base de conhecimento. "
                             "Para criar uma rotina ou documento no cofre, use propor_documento."}
        return {"id": pid, "situacao": "pendente", "versao": None, "automatica": False,
                "aviso": f"Mesmo sendo agente admin, mudanças em {', '.join(fora)} esperam a aprovação de uma pessoa no portal. "
                         "Avise a pessoa para abrir Fóton > Agentes > o agente e aprovar a proposta."}
    return {"id": pid, "situacao": "pendente", "versao": None, "automatica": False}


# O que o agente admin aprova sozinho na própria definição. Skills, credenciais, autonomia e modelo
# ampliam o poder do agente e esperam uma pessoa (v0.8).
CAMPOS_AUTO_APROVADOS = {"instrucoes", "regras", "observacoes"}


def _campos_alterados(base, cadastro: dict, nova: dict | None) -> set[str]:
    """Campos da definição que a proposta muda em relação à versão publicada. Proposta só de texto não muda nenhum."""
    if nova is None:
        return set()
    versao = base.agente_versao(cadastro["id"])
    atual = {**DEFINICAO_INICIAL, **(versao["definicao"] if versao else {})}
    atual["credenciais"] = validar_credenciais(atual.get("credenciais"))
    return {k for k in nova if nova[k] != atual.get(k)}
