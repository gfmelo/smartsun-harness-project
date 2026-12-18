"""Empresas licenciadas (v0.10): só elas têm direito de movimentar informações no Fóton.

A SmartSun é um grupo de empresas. O Fóton foi licenciado para as empresas do cadastro (tabela
`empresas`); informação ligada a uma empresa de fora é recusada com a mensagem de licença.

Regras (ver decisão 0014 no cofre técnico):
- Cadastro ligado (pelo menos uma empresa ativa): documento, aprendizado e rotina precisam trazer a
  empresa (CNPJ, razão social ou apelido). Sem empresa ou com empresa de fora: recusa com MENSAGEM.
- Cadastro vazio: nada é exigido (banco antigo continua funcionando até a primeira empresa entrar).
- Áreas isentas (padrão: o cofre "comercial", onde os vendedores lançam informação): nunca bloqueiam.
  Se a empresa for informada e licenciada, fica ligada; senão o documento entra sem empresa.
Os dados reais das empresas ficam no banco da VPS (foton empresa importar), nunca no Git.
"""
from __future__ import annotations

import re

MENSAGEM_PADRAO = "Esta empresa não foi licenciada, entre em contato com o time de desenvolvimento"


class EmpresaNaoLicenciada(ValueError):
    """Informação sem empresa ou ligada a uma empresa fora do cadastro."""


def so_digitos(texto: str | None) -> str:
    return re.sub(r"\D", "", str(texto or ""))


def cnpj_valido(cnpj: str) -> bool:
    """Confere os dois dígitos verificadores (14 dígitos, não repetidos)."""
    d = so_digitos(cnpj)
    if len(d) != 14 or len(set(d)) == 1:
        return False
    for tam in (12, 13):
        pesos = ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if tam == 12 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
        soma = sum(int(x) * p for x, p in zip(d[:tam], pesos))
        dv = 11 - soma % 11
        dv = 0 if dv >= 10 else dv
        if int(d[tam]) != dv:
            return False
    return True


def formatar_cnpj(cnpj: str) -> str:
    d = so_digitos(cnpj)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else cnpj


def mensagem_licenca(contato: str = "") -> str:
    """"Esta empresa não foi licenciada, entre em contato com o time de desenvolvimento pelo <contato>"."""
    return f"{MENSAGEM_PADRAO} pelo {contato.strip()}" if contato and contato.strip() else MENSAGEM_PADRAO
