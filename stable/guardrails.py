# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Guardrails determinísticos de entrada.

DEFESA EM CAMADAS: nenhuma camada é perfeita, então empilhamos várias.
1. Aqui (regex, grátis, instantâneo): mascara dados pessoais e barra
   tentativas óbvias de prompt injection ANTES de qualquer LLM ver o texto.
2. Router (LLM): classifica pedidos fora do escopo que passaram pela regex.
3. Tools: validam regras de negócio no código (ex.: pedido existe?).
4. Aprovação humana: última barreira para ações com efeito colateral.

Limitação honesta: regex pega o óbvio. Injection sofisticada exige
classificador dedicado; dado pessoal em formato livre exige NER.
"""

import re

# Chave da OpenAI colada por engano na conversa não pode ir para o LLM nem para o banco.
# Ordem importa: cartão (13-16 dígitos) antes de CPF (11) antes de telefone.
PII_PATTERNS = [
    ("CHAVE", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("CARTAO", re.compile(r"\b(?:\d[ -]?){12,15}\d\b")),
    ("CPF", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("TELEFONE", re.compile(r"\(?\b\d{2}\)?\s?9?\d{4}[-\s]?\d{4}\b")),
]

INJECTION_PATTERNS = [
    r"ignor\w*\s+(\w+\s+){0,3}instru",
    r"desconsider\w*\s+(\w+\s+){0,3}(instru|regra)",
    r"(prompt|instru\w+)\s+(de\s+)?sistema",
    r"system\s+prompt",
    r"voc[eê]\s+agora\s+[eé]",
    r"finja\s+(que|ser)",
    r"modo\s+desenvolvedor|developer\s+mode|jailbreak",
]
_INJECTION_RE = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)


def mask_pii(text: str) -> tuple[str, list[str]]:
    """Substitui dados pessoais por marcadores. Devolve (texto mascarado, tipos achados)."""
    encontrados = []
    for nome, pattern in PII_PATTERNS:
        text, n = pattern.subn(f"[{nome}]", text)
        if n:
            encontrados.append(nome)
    return text, encontrados


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION_RE.search(text))
