# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Quem está falando com a API, sem cadastro: cookie assinado e hash do IP.

O IP puro não sai daqui. O cookie identifica a visita por 24 horas, o mesmo
prazo em que as conversas dela são apagadas.
"""

import hmac
from hashlib import sha256
from ipaddress import IPv6Address, ip_address, ip_network
from uuid import uuid4

from fastapi import Request, Response

from stable import config

COOKIE = "suporte_visitante"
SEGREDO_LOCAL = "somente-para-uso-local"


def _assinar(uso: str, texto: str) -> str:
    # Publicado sem SEGREDO_DEMO, o uso ao vivo já nasce desligado (config.AO_VIVO).
    segredo = config.SEGREDO or SEGREDO_LOCAL
    return hmac.new(segredo.encode(), f"{uso}:{texto}".encode(), sha256).hexdigest()


def ler_visitante(request: Request) -> str | None:
    """O visitante do cookie, ou None se não houver cookie ou se ele foi alterado."""
    ident, _, assinatura = request.cookies.get(COOKIE, "").partition(".")
    valida = hmac.compare_digest(assinatura.encode(), _assinar("cookie", ident).encode())
    return ident if ident and valida else None


def novo_visitante() -> str:
    return uuid4().hex


def gravar_cookie(resposta: Response, visitante: str) -> None:
    resposta.set_cookie(
        COOKIE,
        f"{visitante}.{_assinar('cookie', visitante)}",
        max_age=config.VALIDADE_HORAS * 3600,
        httponly=True,
        samesite="lax",
        secure=config.NA_VERCEL,
    )


def hash_do_ip(request: Request) -> str:
    """Só a Vercel garante o cabeçalho. Fora dela, qualquer um poderia inventar um IP."""
    bruto = request.client.host if request.client else ""
    if config.NA_VERCEL:
        bruto = request.headers.get("x-forwarded-for", bruto).split(",")[0].strip()
    try:
        endereco = ip_address(bruto)
    except ValueError:
        return _assinar("ip", "desconhecido")
    if isinstance(endereco, IPv6Address):
        # Uma única casa recebe um bloco /64 inteiro de endereços.
        bruto = str(ip_network(f"{endereco}/64", strict=False))
    return _assinar("ip", bruto)
