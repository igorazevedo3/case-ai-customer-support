# case-ai-customer-support

[![CI](https://github.com/igorazevedo3/case-ai-customer-support/actions/workflows/ci.yml/badge.svg)](https://github.com/igorazevedo3/case-ai-customer-support/actions/workflows/ci.yml)

**One customer support agent, built three times (Alpha → Beta → Stable), to show what separates an LLM demo from a system a company can run. From Beta to Stable, answer correctness went from 80% to 88% in the evals.**

- **Problem.** A support chatbot demo is quick to build. In real use, it can route a request to the wrong place, answer without a source or take an action nobody approved.
- **Solution.** A router sends each message to a specialist agent for orders, policies or complaints. Policy answers cite their source, and a support ticket only opens after a person approves it.
- **What makes it different.** Beta and Stable were measured on the same 25 cases. The first multi-agent version dropped correctness to 68%, and the evals caught it before the fix.
- **Results.** Groundedness went from 80% to 89%, while correct tool use slipped from 100% to 96%. A typical turn costs US$ 0.0001–0.0005.
- **Limits.** The store and its data are fictional, each score comes from a single run, and it is not deployed.

> **A self-directed AI Engineering study case, created by [Igor Vaz](https://github.com/igorazevedo3) and built with AI assistance.**
> I set the goals, scope, architecture decisions and review criteria; the code was written in AI pair programming
> with Claude Code. The store ("Lojinha Pixel"), its orders and policies are fictional. This is an educational project, not a production system.

![Web chat demo: order lookup, policy question answered via RAG with source citation, and a support ticket paused for human approval and edited before execution](docs/demo.gif)

*Stable version: order lookup, a policy answer grounded in retrieved documents (with source), and a ticket that only
opens after a human approves (and edits) it. Each turn shows tokens, cost and latency.*

## The three stages

| Stage | Goal | What it adds |
|---|---|---|
| [**Alpha**](alpha/) | The 80/20 of an agent | LLM + tool calling, the ReAct loop, state, short-term memory, tracing. Same agent built twice: `create_agent` (high level) and `StateGraph` (by hand) |
| [**Beta**](beta/) | What the market expects | Intent triage with structured output, RAG with citations, human-in-the-loop (approve / edit / reject), persistent memory, context budget, unit tests with fake LLMs, LangSmith evals |
| [**Stable**](stable/) | How a company would run it | Router + specialist agents (subgraphs), FastAPI with SSE streaming, web chat, Postgres + pgvector, PII masking and prompt-injection guardrails, cost/latency per turn, Docker, CI with a real Postgres |

Each stage has its own README (in Portuguese, written as study notes) explaining every concept and the reasoning behind it.

## Stable architecture

```mermaid
flowchart LR
    client([Web chat / HTTP]) --> api[FastAPI<br/>API key · SSE]
    api --> guard[guardrail<br/>PII masking · injection]
    guard -->|injection| block[fixed reply]
    guard --> router[router<br/>structured output]
    router -->|out of scope| refuse[fixed reply]
    router -->|greeting| greet[fixed reply]
    router -->|order| orders[orders agent]
    router -->|policy| policies[policies agent]
    router -->|complaint| complaints[complaints agent]
    complaints -->|open ticket| hitl{{human approval<br/>approve · edit · reject}}
    policies -.->|RAG| pg[(Postgres<br/>orders · tickets<br/>pgvector · checkpoints)]
    orders -.-> pg
    complaints -.-> pg
```

Fixed replies never call an LLM: zero cost, minimal latency, no room to improvise.

## Results

Same 25-case dataset (single and multi-turn conversations), evaluated in LangSmith with `gpt-6-luna`:

| Metric | Type | Beta | Stable |
|---|---|---|---|
| Intent accuracy | deterministic | 92% | 92% |
| Correct tools | deterministic | 100% | 96% |
| Correctness | LLM-as-judge vs. reference | 80% | 88% |
| Groundedness | LLM-as-judge vs. retrieved context | 80% | 89% |

Single runs, so expect run-to-run variance. A typical turn costs **US$ 0.0001–0.0005** at ~1–3k tokens.

## What I learned (the interesting failures)

The most valuable part of this case was what broke, and which safety net caught it:

- **Multi-agent made things worse at first.** The first Stable version dropped correctness from 80% to 68%. With one
  agent holding every tool, routing mistakes were harmless; with isolated specialists, a policy question routed as a
  complaint landed on an agent with no access to policies. **Evals** caught the regression; the fix was a deliberate tool overlap.
- **Human-in-the-loop earned its place.** In a real browser session, an ambiguous message ("I want my money back")
  led an agent to try opening a refund ticket on its own. The **approval step** stopped it.
- **Some bugs only exist in production infrastructure.** A Postgres row-format bug passed every in-memory test and
  was caught only by the **CI integration tests** against a real Postgres + pgvector.
- **LLM judges need the right context.** Several eval "failures" were the judge's fault (it couldn't see tool results
  or the user's own words). Fixing the evaluator is legitimate; editing the dataset to raise the score is not.
- **Context trimming can break the API.** A naive `messages[-6:]` can start with an orphan tool message, which the
  provider rejects. Token-budget trimming that starts on a human message avoids it.

## Tech stack

LangChain · LangGraph · LangSmith (tracing, evals, Studio) · OpenAI (`gpt-6-luna`, `text-embedding-3-small`) ·
FastAPI · Postgres + pgvector · Chroma (Beta) · SQLite (Beta) · pytest · openevals · Docker · GitHub Actions · uv

## Quickstart

```bash
uv sync
cp .env.example .env        # add OPENAI_API_KEY (and LANGSMITH_API_KEY for tracing/evals)

uv run python -m alpha.chat                 # Alpha: terminal chat
uv run python -m beta.chat                  # Beta: RAG + human approval + persistent memory
uv run uvicorn stable.api.main:app          # Stable: API + web chat at http://127.0.0.1:8000 (key: dev-key)
uv run langgraph dev                        # LangGraph Studio with all graphs

docker compose up --build                   # Stable with Postgres + pgvector

./scripts/verify.sh                         # quality gate: compile + tests (no API cost)
uv run python -m stable.evals.run_evals     # evals in LangSmith (a few cents)
```

## Repository layout

```
alpha/      minimal agent (high-level and hand-built versions)
beta/       triage, RAG, human-in-the-loop, SQLite, evals
stable/     multi-agent graph, API + web chat, Postgres runtime, guardrails, observability
tests/      unit tests with fake LLMs + Postgres integration tests (CI)
docs/       demo assets
```

## Known limitations

Regex guardrails only catch obvious PII and injection attempts; authentication is a single API key; conversation
history is trimmed, not summarized; cost is measured but not capped; there is no deployment. These are listed, with
next steps, in [`stable/README.md`](stable/README.md).

## Authorship and AI disclosure

Created and directed by [Igor Vaz](https://github.com/igorazevedo3) as a study case in AI Engineering / Forward Deployed
Engineering. Implementation was done with AI pair programming (Claude Code): commits carry a `Co-Authored-By` trailer
for transparency. Every stage was planned through interviews about scope and trade-offs, validated with tests and
evals, and reviewed before moving on.

## License

[MIT](LICENSE)
