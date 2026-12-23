# AI Customer Support

[![CI](https://github.com/igorazevedo3/case-ai-customer-support/actions/workflows/ci.yml/badge.svg)](https://github.com/igorazevedo3/case-ai-customer-support/actions/workflows/ci.yml) · [Leia em português](README.pt.md) · **[See the case](https://case-ai-customer-support.vercel.app/en)** · [Open the demo](https://case-ai-customer-support.vercel.app/demo)

**One customer support agent, built three times (Alpha → Beta → Stable), to show what separates an LLM demo from a system a company can run. From Beta to Stable, answer correctness went from 80% to 88% in the evals.**

- **Problem.** A support chatbot demo is quick to build. In real use, it can route a request to the wrong place, answer without a source or take an action nobody approved.
- **Solution.** A router sends each message to a specialist agent for orders, policies or complaints. Policy answers cite their source, and a support ticket only opens after a person approves it.
- **What makes it different.** Beta and Stable were measured on the same 25 cases. The first multi-agent version dropped correctness to 68%, and the evals caught it before the fix.
- **Results.** Groundedness went from 80% to 89%, while correct tool use slipped from 100% to 96%. A typical turn costs US$ 0.0001–0.0005.
- **Limits.** The store and its data are fictional, and each score comes from a single run.

| You want to | Start here |
|---|---|
| See the value, no code | [Case page](https://case-ai-customer-support.vercel.app/en), then the [recorded conversation](https://case-ai-customer-support.vercel.app/demo?exemplo=reclamacao), without a key |
| Review the engineering | [Technical mode](https://case-ai-customer-support.vercel.app/demo?exemplo=reclamacao&tecnico=1), [agent graph](stable/graph.py), [visitor isolation](stable/api/main.py), [tests](tests/stable/test_visitante.py), [scores and what went wrong](stable/README.md) and [decisions](docs/decisoes.md) |
| Chat with the agent | [Live demo](https://case-ai-customer-support.vercel.app/demo?chave=1), with [your OpenAI key](#your-openai-key) |
| Clone and adapt | [Run it on your machine](#run-it-on-your-machine), [use your own store](#use-your-own-store), [publish your copy](#publish-your-copy) and [change the branding](#change-the-branding) |

![Web chat demo: order lookup, policy question answered via RAG with source citation, and a support ticket paused for human approval and edited before execution](docs/demo.gif)

*Stable version, recorded on December 18, 2026, before the current branding: order lookup, a policy answer grounded in retrieved documents (with source), and a ticket that only opens after a human approves (and edits) it. The demo replays this same session.*

The demo and the stage READMEs are in Portuguese. The case page is in both languages.

## The three stages

| Stage | Goal | What it adds |
|---|---|---|
| [**Alpha**](alpha/) | The 80/20 of an agent | LLM + tool calling, the ReAct loop, state, short-term memory, tracing. Same agent built twice: `create_agent` (high level) and `StateGraph` (by hand) |
| [**Beta**](beta/) | What the market expects | Intent triage with structured output, RAG with citations, human-in-the-loop (approve / edit / reject), persistent memory, context budget, unit tests with fake LLMs, LangSmith evals |
| [**Stable**](stable/) | How a company would run it | Router + specialist agents (subgraphs), FastAPI with SSE streaming, web chat, Postgres, PII masking and prompt-injection guardrails, isolation between visitors, cost/latency per turn, Docker, CI with a real Postgres |

Each stage has its own README (in Portuguese, written as study notes) explaining every concept and the reasoning behind it.

## Stable architecture

```mermaid
flowchart LR
    client([Web chat / HTTP]) --> api[FastAPI<br/>visitor's key or API key · SSE]
    api --> guard[guardrail<br/>PII masking · injection]
    guard -->|injection| block[fixed reply]
    guard --> router[router<br/>structured output]
    router -->|out of scope| refuse[fixed reply]
    router -->|greeting| greet[fixed reply]
    router -->|order| orders[orders agent]
    router -->|policy| policies[policies agent]
    router -->|complaint| complaints[complaints agent]
    complaints -->|open ticket| hitl{{human approval<br/>approve · edit · reject}}
    policies -.->|RAG| idx[(policy index)]
    orders -.-> pg[(Postgres<br/>orders · tickets<br/>conversations)]
    complaints -.-> pg
```

Fixed replies skip the specialist agents. When the guardrail blocks a message, no LLM is called at all.

## Results

Same 25-case dataset (single and multi-turn conversations), evaluated in LangSmith with `gpt-6-luna`:

| Metric | Type | Beta | Stable |
|---|---|---|---|
| Intent accuracy | deterministic | 92% | 92% |
| Correct tools | deterministic | 100% | 96% |
| Correctness | LLM-as-judge vs. reference | 80% | 88% |
| Groundedness | LLM-as-judge vs. retrieved context | 80% | 89% |

Single runs, so expect run-to-run variance. The per-case scores are in LangSmith, not in this repository. A typical turn costs **US$ 0.0001–0.0005** at ~1–3k tokens.

**How to read this:** 3 of the 25 answers are still wrong. That does not invalidate the solution. It is a warning to keep improving, with evals over time.

## What I learned (the interesting failures)

The most valuable part of this case was what broke, and which safety net caught it:

- **Multi-agent made things worse at first.** The first Stable version dropped correctness from 80% to 68%. With one
  agent holding every tool, routing mistakes were harmless; with isolated specialists, a policy question routed as a
  complaint landed on an agent with no access to policies. **Evals** caught the regression; the fix was a deliberate tool overlap.
- **Human-in-the-loop earned its place.** In a real browser session, an ambiguous message ("I want my money back")
  led an agent to try opening a refund ticket on its own. The **approval step** stopped it.
- **Some bugs only exist in production infrastructure.** A Postgres row-format bug passed every in-memory test and
  was caught only by the **CI integration tests** against a real Postgres.
- **LLM judges need the right context.** Several eval "failures" were the judge's fault (it couldn't see tool results
  or the user's own words). Fixing the evaluator is legitimate; editing the dataset to raise the score is not.
- **Context trimming can break the API.** A naive `messages[-6:]` can start with an orphan tool message, which the
  provider rejects. Token-budget trimming that starts on a human message avoids it.

## Your OpenAI key

The recorded conversation needs no key. To chat live, the demo uses your key. A typical message costs less than US$ 0.001, on your account.

- **It is not stored.** The key stays in the memory of the page and is gone when you reload it. It passes through the server on each message and does not go to the database, the log or LangSmith. There are [tests](tests/stable/test_visitante.py) for this.
- **It is never swapped.** A conversation that starts with your key only uses your key. If it fails, no other key takes its place.
- **Other visitors cannot see your conversation.** Each visit only reaches its own conversations and tickets, and they are deleted after 24 hours. Whoever hosts the demo has access to the database.
- **Create a key just for this,** with a [short expiry and a spending limit](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety), and revoke it afterwards. If you would rather not send a key to someone else's server, run the project on your machine.

The messages go to OpenAI. Do not write personal data.

## Run it on your machine

You need [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/igorazevedo3/case-ai-customer-support.git
cd case-ai-customer-support
uv run uvicorn stable.api.main:app
```

The case page opens at http://127.0.0.1:8000/en and the demo at http://127.0.0.1:8000/demo. The recorded conversation needs no key. To chat live, type your key on the page.

The other stages, the evals and access from another system use a key kept in `.env`:

```bash
cp .env.example .env                        # add OPENAI_API_KEY
uv run python -m alpha.chat                 # Alpha: terminal chat
uv run python -m beta.chat                  # Beta: RAG + human approval + persistent memory
uv run langgraph dev                        # LangGraph Studio with all graphs
docker compose up --build                   # Stable with Postgres
./scripts/verify.sh                         # quality gate: compile + tests (no API cost)
uv run python -m stable.evals.run_evals     # evals in LangSmith (a few cents)
```

## Use your own store

| What | Where |
|---|---|
| Orders | `SEED_PEDIDOS` in `beta/db.py` and the `insert` in `stable/schema.sql`. For your real system, write another `Store` in `stable/store.py` |
| Store policies | The `.md` files in `beta/knowledge/`. Each `##` title becomes a searchable passage |
| What each agent says and does | `stable/agents/prompts.py` and `SPECIALISTS` in `stable/graph.py` |
| Actions that need approval | `SENSITIVE_TOOLS` in `stable/config.py` |
| Test conversations | `beta/evals/dataset.py`. Without them, you cannot tell if it works |
| Recorded conversation | `stable/api/gravacao.json` |

## Publish your copy

The project is ready for Vercel and Supabase. Follow part 3 of [.env.example](.env.example): two SQL files to paste, [stable/schema.sql](stable/schema.sql) and [stable/usuario.sql](stable/usuario.sql), and two variables. It can share a Supabase project you already use. Without them, the case page and the recorded conversation work, and live chat stays off.

## Change the branding

| What | Where |
|---|---|
| Name, signature and links | `stable/api/marca.py` |
| Colors and fonts | top of `stable/api/static/base.css` |
| Logo | `stable/api/static/logo-iamv.png` |
| Text on the case page | `stable/api/textos_case.py` |

## Tech stack

LangChain · LangGraph · LangSmith (tracing, evals, Studio) · OpenAI (`gpt-6-luna`, `text-embedding-3-small`) ·
FastAPI · Postgres + pgvector · SQLite (Beta) · pytest · openevals · Docker · GitHub Actions · uv

```
alpha/      minimal agent (high-level and hand-built versions)
beta/       triage, RAG, human-in-the-loop, SQLite, evals
stable/     multi-agent graph, API, case page and demo, Postgres runtime, guardrails, observability
tests/      tests with fake LLMs + Postgres integration tests (CI)
docs/       plan, decisions and demo assets
```

## Known limitations

- Regex guardrails only catch obvious PII and injection attempts.
- Conversation history is trimmed, not summarized.
- Each person can start 20 conversations a day on the published demo. Cost is measured, but the spending limit is the one you set on your key.
- If the key fails right after an approval, the ticket is already open, and the answer to the customer does not arrive.

These are listed, with next steps, in [`stable/README.md`](stable/README.md).

## Authorship and AI disclosure

Created and directed by [Igor Vaz](https://github.com/igorazevedo3) as a study case in AI Engineering / Forward Deployed
Engineering. Implementation was done with AI pair programming (Claude Code): commits carry a `Co-Authored-By` trailer
for transparency. Every stage was planned through interviews about scope and trade-offs, validated with tests and
evals, and reviewed before moving on. The store ("Lojinha Pixel"), its orders and policies are fictional.

## Contributing

Forks and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). To report a security problem in private, see [SECURITY.md](SECURITY.md).

## License

Code under [MIT](LICENSE). The IAMV Consulting name and logo are not covered by the license: replace them in your copy.

Made by [Igor Vaz](https://www.linkedin.com/in/igor-vaz/) · [IAMV Consulting](https://lp.iamv-consulting.com.br/).
