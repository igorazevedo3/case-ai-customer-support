# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Ponto único de troca de marca, junto com as cores no topo de static/base.css e o logo."""

NOME = "AI Customer Support"
EMPRESA = "IAMV Consulting"
ASSINATURA = f"Igor Vaz · {EMPRESA}"
LOGO = "/static/logo-iamv.png"
SITE = "https://lp.iamv-consulting.com.br/"
LINKEDIN = "https://www.linkedin.com/in/igor-vaz/"
REPOSITORIO = "https://github.com/igorazevedo3/case-ai-customer-support"
FONTES = (
    "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700"
    "&family=Montserrat:wght@700;800&display=swap"
)


def arquivo(caminho: str) -> str:
    return f"{REPOSITORIO}/blob/main/{caminho}"
