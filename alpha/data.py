# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Dados fictícios da Lojinha Pixel.

No mundo real isso seria um banco de dados (pedidos) e uma base de
conhecimento (FAQ). No Alfa usamos dicionários em memória para focar
no agente, não na infraestrutura.

Evolução prevista:
- Beta: FAQ vira RAG (embeddings + vector store); pedidos vão para SQLite.
- Estável: integrações reais via API (ex.: sistema de pedidos, Zendesk).
"""

PEDIDOS: dict[str, dict] = {
    "1001": {
        "cliente": "Ana Souza",
        "status": "entregue",
        "itens": ["Fone Bluetooth X200"],
        "valor": 249.90,
        "data_compra": "2026-12-01",
        "previsao_entrega": "2026-12-06",
    },
    "1002": {
        "cliente": "Bruno Lima",
        "status": "em transporte",
        "itens": ["Teclado Mecânico K7", "Mouse Gamer M3"],
        "valor": 589.80,
        "data_compra": "2026-12-12",
        "previsao_entrega": "2026-12-20",
    },
    "1003": {
        "cliente": "Carla Mendes",
        "status": "aguardando pagamento",
        "itens": ["Monitor 27 polegadas"],
        "valor": 1399.00,
        "data_compra": "2026-12-17",
        "previsao_entrega": None,
    },
    "1004": {
        "cliente": "Diego Rocha",
        "status": "atrasado",
        "itens": ["Smartwatch S5"],
        "valor": 899.00,
        "data_compra": "2026-12-02",
        "previsao_entrega": "2026-12-10",
    },
}

# Cada item tem palavras-chave para uma busca simples por sobreposição de palavras.
# (No Beta trocamos isso por busca semântica, que entende sinônimos.)
FAQ: list[dict] = [
    {
        "pergunta": "Qual o prazo de entrega?",
        "resposta": "Capitais: 3 a 5 dias úteis. Demais regiões: 5 a 10 dias úteis após a confirmação do pagamento.",
        "palavras_chave": ["prazo", "entrega", "demora", "chega", "frete"],
    },
    {
        "pergunta": "Como funciona a troca?",
        "resposta": "Trocas em até 7 dias corridos após o recebimento, com o produto na embalagem original. Solicite pelo suporte.",
        "palavras_chave": ["troca", "trocar", "devolver", "devolução", "arrependimento"],
    },
    {
        "pergunta": "Como funciona o reembolso?",
        "resposta": "Reembolso em até 10 dias úteis após recebermos o produto devolvido. Cartão: estorno na fatura. Pix: devolvido na mesma chave.",
        "palavras_chave": ["reembolso", "estorno", "dinheiro", "devolução", "ressarcimento"],
    },
    {
        "pergunta": "Quais formas de pagamento são aceitas?",
        "resposta": "Pix, boleto (vence em 3 dias) e cartão de crédito em até 10x sem juros.",
        "palavras_chave": ["pagamento", "pagar", "pix", "boleto", "cartão", "parcelar", "parcela"],
    },
    {
        "pergunta": "O produto tem garantia?",
        "resposta": "Todos os produtos têm 12 meses de garantia do fabricante, além dos 90 dias de garantia legal.",
        "palavras_chave": ["garantia", "defeito", "quebrou", "estragou"],
    },
]

# "Banco" de tickets abertos durante a execução (perdido ao reiniciar).
TICKETS: list[dict] = []
