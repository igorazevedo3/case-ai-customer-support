# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Textos da página do case. As seções são as mesmas em todos os cases da IAMV.

Os números vêm da tabela de evals em stable/README.md, e um teste compara os dois.
"""

PT = {
    "descricao": "Case de AI Engineering da IAMV Consulting. Veja a demo, os resultados medidos e o código.",
    "pular": "Ir para o conteúdo",
    "secoes": "Seções",
    "menu": ("Resultado", "Como avaliar", "Como usar"),
    "outro": "Read in English",
    "tipo": "Case de AI Engineering",
    "titulo": "A IA quer abrir um chamado.",
    "destaque": "Você aprova?",
    "chamada": "O AI Customer Support encaminha cada mensagem ao agente certo, responde com a fonte da política da loja "
               "e só abre um chamado depois que uma pessoa aprova.",
    "ver": "Ver a conversa",
    "conversar": "Conversar com a IA",
    "apoio": "A conversa é gravada e leva uns dois minutos. Não precisa de cadastro nem de chave.",
    "prova": "Quem decide é uma pessoa",
    "cliente": "O cliente escreveu",
    "pediu": "A IA pediu para abrir um chamado",
    "decidiu": "O atendente mudou o motivo e aprovou",
    "fonte": "Sessão real, gravada em 18/12/2026. A loja é fictícia.",
    "problema": ("O problema",
                 "Montar um chatbot de suporte é rápido. No uso real, ele pode mandar o pedido para o lugar errado, "
                 "responder sem fonte ou tomar uma ação que ninguém aprovou."),
    "solucao": ("A solução",
                "Um roteador escolhe entre três agentes: pedidos, políticas e reclamações. Cada um só alcança as "
                "ferramentas dele. O que muda algo na loja para e espera uma pessoa."),
    "resultado": "As respostas certas foram de 80% para 88%. Os evals mostram o que melhorar.",
    "numeros": (
        ("88%", "respostas certas na versão atual. Na anterior, com um agente só, eram 80%"),
        ("89%", "respostas apoiadas nas políticas da loja. Na anterior, eram 80%"),
        ("68%", "respostas certas na primeira tentativa com vários agentes. Os evals pegaram a queda"),
        ("US$ 0,0005", "por mensagem típica, no máximo. No mínimo, US$ 0,0001"),
    ),
    "leitura": ("Como ler esse resultado",
                "Das 25 conversas de teste, 3 ainda terminam em resposta errada, e o uso correto das ferramentas caiu "
                "de 100% para 96%. Isso não invalida a solução. É um alerta para continuar melhorando, com evals ao "
                "longo do tempo. Cada versão rodou uma vez, e um LLM dá parte das notas, então elas variam entre "
                "rodadas. A loja e os pedidos são fictícios."),
    "metodo": "Ver as notas e o que deu errado",
    "avaliar": "Como avaliar",
    "valor": ("Quero entender o valor", "Dois minutos, sem código"),
    "passos": ("Abra a demo e escolha “Meu pedido atrasou”.",
               "Veja a IA parar e pedir aprovação.",
               "Aprove e leia a resposta ao cliente."),
    "politica": "Ver uma resposta com a fonte da política",
    "abrir": "Abrir a demo",
    "engenharia": ("Quero avaliar a engenharia", "Código, medição e decisões"),
    "tecnico": "Demo com o modo técnico aberto",
    "arquivos": (("stable/graph.py", "Grafo dos agentes, em LangGraph"),
                 ("stable/evals/run_evals.py", "Evals, com as mesmas 25 conversas nas duas versões"),
                 ("docs/decisoes.md", "Registro de decisões")),
    "repositorio": "Abrir o repositório",
    "usar": "Como usar",
    "gratis": ("De graça, na demo",
               "Uma conversa gravada, com três situações: pedido, política da loja e reclamação.",
               "Escolher uma situação"),
    "chave": ("Com a sua chave da OpenAI",
              "Converse ao vivo. Custa menos de US$ 0,001 por mensagem típica, na sua conta. A chave não é gravada, e "
              "outro visitante não vê a sua conversa.",
              "Usar a minha chave"),
    "maquina": ("Na sua máquina",
                "Clone o projeto e rode com três comandos. O guia também diz como trocar os pedidos e as políticas.",
                "Ver o passo a passo"),
    "guia": "README.pt.md#rode-na-sua-máquina",
    "papel": "Definição do produto, decisões e direção dos agentes que escreveram o código.",
    "licenca": "Código aberto sob licença MIT.",
    "site": "Site da IAMV",
}

EN = {
    "descricao": "An AI engineering case by IAMV Consulting. See the demo, the measured results and the code.",
    "pular": "Skip to content",
    "secoes": "Sections",
    "menu": ("Results", "How to review", "How to use"),
    "outro": "Ler em português",
    "tipo": "AI engineering case",
    "titulo": "The AI wants to open a ticket.",
    "destaque": "Do you approve?",
    "chamada": "AI Customer Support sends each message to the right agent, answers with the source of the store policy "
               "and only opens a ticket after a person approves it.",
    "ver": "See the conversation",
    "conversar": "Chat with the AI",
    "apoio": "The conversation is recorded and takes about two minutes. No sign-up, no key. The demo is in Portuguese.",
    "prova": "A person decides",
    "cliente": "The customer wrote",
    "pediu": "The AI asked to open a ticket",
    "decidiu": "The support agent changed the reason and approved",
    "fonte": "A real session, recorded on December 18, 2026. The store is fictional.",
    "problema": ("The problem",
                 "A support chatbot is quick to build. In real use, it can send a request to the wrong place, answer "
                 "without a source or take an action nobody approved."),
    "solucao": ("The solution",
                "A router picks one of three agents: orders, policies and complaints. Each one only reaches its own "
                "tools. Anything that changes the store stops and waits for a person."),
    "resultado": "Correct answers went from 80% to 88%. Evals show what to improve.",
    "numeros": (
        ("88%", "correct answers in the current version. The previous one, with a single agent, had 80%"),
        ("89%", "answers grounded in the store policies. The previous version had 80%"),
        ("68%", "correct answers on the first try with several agents. The evals caught the drop"),
        ("US$0.0005", "per typical message, at most. At least, US$0.0001"),
    ),
    "leitura": ("How to read this result",
                "Of the 25 test conversations, 3 still end in a wrong answer, and correct tool use slipped from 100% "
                "to 96%. That does not invalidate the solution. It is a warning to keep improving, with evals over "
                "time. Each version ran once, and an LLM gives some of the scores, so they vary between runs. The "
                "store and its orders are fictional."),
    "metodo": "See the scores and what went wrong (in Portuguese)",
    "avaliar": "How to review",
    "valor": ("I want to see the value", "Two minutes, no code"),
    "passos": ("Open the demo and choose “Meu pedido atrasou” (my order is late).",
               "See the AI stop and ask for approval.",
               "Approve it and read the answer to the customer."),
    "politica": "See an answer with the policy source",
    "abrir": "Open the demo",
    "engenharia": ("I want to review the engineering", "Code, measurement and decisions"),
    "tecnico": "Demo with technical mode on",
    "arquivos": (("stable/graph.py", "The agent graph, in LangGraph"),
                 ("stable/evals/run_evals.py", "Evals, with the same 25 conversations in both versions"),
                 ("docs/decisoes.md", "Decision log (in Portuguese)")),
    "repositorio": "Open the repository",
    "usar": "How to use",
    "gratis": ("Free, on the demo",
               "A recorded conversation with three situations: an order, a store policy and a complaint.",
               "Choose a situation"),
    "chave": ("With your OpenAI key",
              "Chat live. It costs less than US$0.001 per typical message, on your account. The key is not stored, and "
              "other visitors cannot see your conversation.",
              "Use my key"),
    "maquina": ("On your machine",
                "Clone the project and run it with three commands. The guide also says how to replace the orders and "
                "the policies.",
                "See the steps"),
    "guia": "README.md#run-it-on-your-machine",
    "papel": "Product definition, decisions and direction of the agents that wrote the code.",
    "licenca": "Open source under the MIT license.",
    "site": "IAMV website",
}

TEXTOS = {"pt": PT, "en": EN}
