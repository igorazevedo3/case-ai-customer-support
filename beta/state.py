# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""State e schemas do Beta.

STATE customizado: estendemos MessagesState com `intent`, preenchido pelo
node de triagem. Qualquer node pode ler/escrever campos do state — é assim
que nodes "conversam" entre si além das mensagens.

STRUCTURED OUTPUT: em vez de pedir texto livre ao LLM e fazer parse, passamos
um schema Pydantic. O modelo é obrigado a responder nesse formato, e
recebemos um objeto Python validado. Ideal para classificação e extração.
"""

from typing import Literal

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field

Intent = Literal["pedido", "politica", "reclamacao", "saudacao", "fora_escopo"]


class Triage(BaseModel):
    """Classificação da intenção do cliente."""

    intent: Intent = Field(description="Intenção da última mensagem do cliente.")
    justificativa: str = Field(description="Motivo da classificação, em uma frase.")


class SupportState(MessagesState):
    intent: Intent | None
