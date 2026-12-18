# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Configuração compartilhada pelas duas versões do agente (alto e baixo nível).

Fica num arquivo só para garantir que `agent_high.py` e `agent_graph.py`
usem exatamente o mesmo modelo e o mesmo prompt — assim a comparação entre
eles é justa: a única diferença é COMO o agente é montado.
"""

import os

from dotenv import load_dotenv

# Lê o arquivo .env da raiz e joga as variáveis em os.environ.
# - OPENAI_API_KEY: usada automaticamente pelo langchain-openai.
# - LANGSMITH_*: se LANGSMITH_TRACING=true, TODA chamada de LLM e de tool
#   vira um trace no LangSmith, sem nenhuma linha extra de código.
load_dotenv()

# Formato "provedor:modelo". O init_chat_model usa o prefixo para saber
# qual integração carregar (aqui, langchain-openai).
MODEL = os.getenv("OPENAI_MODEL", "openai:gpt-6-luna")

# O system prompt é o "contrato de comportamento" do agente.
# Repare que ele diz QUANDO usar cada tool — o modelo decide sozinho
# chamar uma tool com base nessas instruções + nas docstrings das tools.
SYSTEM_PROMPT = """Você é o assistente de suporte da Lojinha Pixel, um e-commerce de eletrônicos.

Regras:
- Responda sempre em português, de forma curta e cordial.
- Para dúvidas sobre status, entrega ou itens de um pedido, use a tool `consultar_pedido`.
- Para dúvidas gerais (prazos, trocas, reembolso, pagamento), use a tool `buscar_faq`
  e responda APENAS com base no que ela retornar.
- Se o cliente relatar um problema que você não consegue resolver (produto com defeito,
  pedido extraviado, cobrança errada), use `abrir_ticket` e informe o número do ticket.
- Nunca invente informação de pedido, prazo ou política. Se não souber, diga que não sabe.
"""
