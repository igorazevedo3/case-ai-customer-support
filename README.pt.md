# AI Customer Support

[![CI](https://github.com/igorazevedo3/case-ai-customer-support/actions/workflows/ci.yml/badge.svg)](https://github.com/igorazevedo3/case-ai-customer-support/actions/workflows/ci.yml) · [Read in English](README.md) · **[Ver o case](https://case-ai-customer-support.vercel.app/pt)** · [Abrir a demo](https://case-ai-customer-support.vercel.app/demo)

**Um agente de suporte ao cliente, construído três vezes (Alfa → Beta → Estável), para mostrar o que separa uma demo de LLM de um sistema que uma empresa consegue operar. Do Beta ao Estável, as respostas certas foram de 80% para 88% nos evals.**

- **Problema.** Montar um chatbot de suporte é rápido. No uso real, ele pode mandar o pedido para o lugar errado, responder sem fonte ou tomar uma ação que ninguém aprovou.
- **Solução.** Um roteador envia cada mensagem a um agente especialista: pedidos, políticas ou reclamações. A resposta sobre política cita a fonte, e um chamado só abre depois que uma pessoa aprova.
- **O que tem de diferente.** Beta e Estável foram medidos nas mesmas 25 conversas. A primeira versão com vários agentes derrubou as respostas certas para 68%, e os evals pegaram a queda antes da correção.
- **Resultados.** As respostas apoiadas nas políticas foram de 80% para 89%, e o uso correto das ferramentas caiu de 100% para 96%. Uma mensagem típica custa de US$ 0,0001 a US$ 0,0005.
- **Limites.** A loja e os dados são fictícios, e cada nota vem de uma única rodada.

| Você quer | Comece por aqui |
|---|---|
| Entender o valor, sem código | [Página do case](https://case-ai-customer-support.vercel.app/pt) e depois a [conversa gravada](https://case-ai-customer-support.vercel.app/demo?exemplo=reclamacao), sem chave |
| Avaliar a engenharia | [Modo técnico](https://case-ai-customer-support.vercel.app/demo?exemplo=reclamacao&tecnico=1), [grafo dos agentes](stable/graph.py), [isolamento entre visitantes](stable/api/main.py), [testes](tests/stable/test_visitante.py), [notas e o que deu errado](stable/README.md) e [decisões](docs/decisoes.md) |
| Conversar com o agente | [Demo ao vivo](https://case-ai-customer-support.vercel.app/demo?chave=1), com a [sua chave da OpenAI](#a-sua-chave-da-openai) |
| Clonar e adaptar | [Rodar na sua máquina](#rode-na-sua-máquina), [usar a sua loja](#usar-a-sua-loja), [publicar a sua cópia](#publicar-a-sua-cópia) e [trocar a marca](#trocar-a-marca) |

![Demo do chat: consulta de pedido, dúvida respondida com a fonte da política e um chamado que espera a aprovação de uma pessoa](docs/demo.gif)

*Versão Estável, gravada em 18/12/2026, antes da marca atual: consulta de pedido, resposta com a fonte da política e um chamado que só abre depois que uma pessoa muda o motivo e aprova. A demo reproduz essa mesma sessão.*

## Os três estágios

| Estágio | Objetivo | O que acrescenta |
|---|---|---|
| [**Alfa**](alpha/) | O essencial de um agente | LLM com ferramentas, ciclo ReAct, estado, memória curta e tracing. O mesmo agente feito duas vezes: `create_agent` (pronto) e `StateGraph` (à mão) |
| [**Beta**](beta/) | O que o mercado espera | Triagem com saída estruturada, RAG com citação, aprovação humana, memória persistente, orçamento de contexto, testes com LLM falso e evals no LangSmith |
| [**Estável**](stable/) | Como uma empresa operaria | Roteador e agentes especialistas, API com streaming, chat web, Postgres, proteção de dados pessoais e contra injection, isolamento entre visitantes, custo e tempo por mensagem, Docker e CI com Postgres de verdade |

Cada estágio tem o próprio README, escrito como nota de estudo.

## Arquitetura do Estável

```mermaid
flowchart LR
    client([Chat web / HTTP]) --> api[FastAPI<br/>chave do visitante ou API key · SSE]
    api --> guard[guardrail<br/>mascara dados · injection]
    guard -->|injection| block[resposta pronta]
    guard --> router[router<br/>saída estruturada]
    router -->|fora do assunto| refuse[resposta pronta]
    router -->|saudação| greet[resposta pronta]
    router -->|pedido| orders[agente de pedidos]
    router -->|política| policies[agente de políticas]
    router -->|reclamação| complaints[agente de reclamações]
    complaints -->|abrir chamado| hitl{{aprovação humana<br/>aprovar · editar · rejeitar}}
    policies -.->|RAG| idx[(índice das políticas)]
    orders -.-> pg[(Postgres<br/>pedidos · chamados<br/>conversas)]
    complaints -.-> pg
```

As respostas prontas não passam pelos especialistas. Quando o guardrail bloqueia a mensagem, nenhum LLM é chamado.

## Resultados

As mesmas 25 conversas, de uma ou mais mensagens, avaliadas no LangSmith com `gpt-6-luna`:

| Métrica | Quem dá a nota | Beta | Estável |
|---|---|---|---|
| Intenção correta | código | 92% | 92% |
| Ferramentas corretas | código | 100% | 96% |
| Resposta certa | LLM, contra a referência | 80% | 88% |
| Resposta apoiada na fonte | LLM, contra os trechos encontrados | 80% | 89% |

Foi uma rodada por versão, então as notas variam. As notas por conversa estão no LangSmith, e não neste repositório.

**Como ler:** 3 das 25 respostas ainda erram. Isso não invalida a solução. É um alerta para continuar melhorando, com evals ao longo do tempo.

## O que deu errado e ensinou mais

- **Vários agentes pioraram o resultado no começo.** As respostas certas caíram de 80% para 68%. Com um agente só, errar o encaminhamento não fazia diferença. Com especialistas isolados, uma dúvida sobre política caía em um agente sem acesso às políticas. Os **evals** pegaram, e a correção foi dar essa ferramenta também ao agente de reclamações.
- **A aprovação humana se pagou.** Em uma sessão real, uma mensagem ambígua ("quero meu dinheiro de volta") levou um agente a tentar abrir um chamado sozinho. A **aprovação** barrou.
- **Alguns erros só existem na infraestrutura real.** Um erro de formato do Postgres passou em todos os testes em memória e só apareceu no **CI**, com um Postgres de verdade.
- **O juiz precisa do contexto certo.** Várias "falhas" eram do avaliador, que não via o resultado das ferramentas. Corrigir o avaliador é legítimo. Mudar as conversas de teste para subir a nota, não.
- **Cortar o histórico pode quebrar a API.** Um corte ingênuo começa com uma resposta de ferramenta sem dono, e a OpenAI recusa. O corte por tokens, começando em uma mensagem do cliente, resolve.

## A sua chave da OpenAI

A conversa gravada não pede chave. Para conversar ao vivo, a demo usa a sua. Uma mensagem típica custa menos de US$ 0,001, na sua conta.

- **Ela não é gravada.** A chave fica na memória da página e some ao recarregar. Ela passa pelo servidor a cada mensagem e não vai para o banco, o log nem o LangSmith. Há [testes](tests/stable/test_visitante.py) para isso.
- **Ela nunca é trocada.** Uma conversa que começa com a sua chave só usa a sua chave. Se ela falhar, nenhuma outra entra no lugar.
- **Outro visitante não vê a sua conversa.** Cada visita só alcança as próprias conversas e os próprios chamados, apagados depois de 24 horas. Quem hospeda a demo tem acesso ao banco.
- **Crie uma chave só para isso,** com [validade curta e limite de gasto](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety), e revogue no fim. Se preferir não enviar uma chave ao servidor de outra pessoa, rode o projeto na sua máquina.

As mensagens vão para a OpenAI. Não escreva dados pessoais.

## Rode na sua máquina

Precisa do [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/igorazevedo3/case-ai-customer-support.git
cd case-ai-customer-support
uv run uvicorn stable.api.main:app
```

A página do case abre em http://127.0.0.1:8000/pt, e a demo, em http://127.0.0.1:8000/demo. A conversa gravada não pede chave. Para conversar ao vivo, digite a sua na página.

Os outros estágios, os evals e o acesso por outro sistema usam uma chave guardada no `.env`:

```bash
cp .env.example .env                        # preencha a OPENAI_API_KEY
uv run python -m alpha.chat                 # Alfa: chat no terminal
uv run python -m beta.chat                  # Beta: RAG, aprovação humana e memória
uv run langgraph dev                        # LangGraph Studio, com todos os grafos
docker compose up --build                   # Estável com Postgres
./scripts/verify.sh                         # compila e testa, sem custo de API
uv run python -m stable.evals.run_evals     # evals no LangSmith (alguns centavos)
```

## Usar a sua loja

| O quê | Onde |
|---|---|
| Pedidos | `SEED_PEDIDOS` em `beta/db.py` e o `insert` em `stable/schema.sql`. Para o seu sistema real, escreva outro `Store` em `stable/store.py` |
| Políticas da loja | Os arquivos `.md` em `beta/knowledge/`. Cada título `##` vira um trecho da busca |
| O que cada agente diz e faz | `stable/agents/prompts.py` e `SPECIALISTS` em `stable/graph.py` |
| Ações que pedem aprovação | `SENSITIVE_TOOLS` em `stable/config.py` |
| Conversas de teste | `beta/evals/dataset.py`. Sem elas, não dá para saber se funciona |
| Conversa gravada | `stable/api/gravacao.json` |

## Publicar a sua cópia

O projeto está pronto para Vercel e Supabase. Siga a parte 3 do [.env.example](.env.example): dois arquivos SQL para colar, o [stable/schema.sql](stable/schema.sql) e o [stable/usuario.sql](stable/usuario.sql), e duas variáveis. Ele pode dividir um projeto do Supabase que você já usa. Sem elas, a página do case e a conversa gravada funcionam, e a conversa ao vivo fica desligada.

## Trocar a marca

| O quê | Onde |
|---|---|
| Nome, assinatura e links | `stable/api/marca.py` |
| Cores e fontes | topo de `stable/api/static/base.css` |
| Logo | `stable/api/static/logo-iamv.png` |
| Textos da página do case | `stable/api/textos_case.py` |

## Tecnologias

LangChain · LangGraph · LangSmith · OpenAI (`gpt-6-luna`, `text-embedding-3-small`) · FastAPI · Postgres e pgvector · SQLite (Beta) · pytest · openevals · Docker · GitHub Actions · uv

```
alpha/      agente mínimo, nas duas versões
beta/       triagem, RAG, aprovação humana, SQLite e evals
stable/     grafo com vários agentes, API, página do case e demo, Postgres, proteções e métricas
tests/      testes com LLM falso e integração com Postgres (CI)
docs/       plano, decisões e gravação da demo
```

## Limitações

- As proteções por regex pegam só dados pessoais e tentativas de injection óbvios.
- O histórico da conversa é cortado, e não resumido.
- Na demo publicada, cada pessoa pode começar 20 conversas por dia. O custo é medido, mas o limite de gasto é o que você põe na sua chave.
- Se a chave falhar logo depois de uma aprovação, o chamado já está aberto, e a resposta ao cliente não chega.

O [README do Estável](stable/README.md) traz os próximos passos de cada uma.

## Autoria e uso de IA

Case idealizado e dirigido por [Igor Vaz](https://github.com/igorazevedo3). O código foi escrito em par com IA (Claude Code), e os commits trazem a linha `Co-Authored-By`. Cada estágio foi planejado em entrevistas sobre escopo, validado com testes e evals e revisado antes do seguinte. A loja ("Lojinha Pixel"), os pedidos e as políticas são fictícios.

## Contribuir

Forks e pull requests são bem-vindos: veja o [CONTRIBUTING.md](CONTRIBUTING.md#como-contribuir). Para avisar de um problema de segurança em particular, veja o [SECURITY.md](SECURITY.md#segurança).

## Licença

Código sob [MIT](LICENSE). O nome e o logo da IAMV Consulting não entram na licença: troque na sua cópia.

Feito por [Igor Vaz](https://www.linkedin.com/in/igor-vaz/) · [IAMV Consulting](https://lp.iamv-consulting.com.br/).
