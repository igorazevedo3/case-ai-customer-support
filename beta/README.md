# Beta — o agente que o mercado pede

Mesmo agente de suporte do Alfa, agora com as peças que separam um protótipo
de algo confiável: **triagem/guardrail, RAG, aprovação humana, memória
persistente, testes e evals**.

## O que mudou (e por quê)

| Problema visto no Alfa | Solução no Beta | Onde |
|---|---|---|
| Respondia "capital da França" | Node `triage` com **structured output** classifica a intenção; fora do escopo vai para resposta fixa | `state.py`, `graph.py` |
| Abriu ticket para pedido 9999 (inexistente) | **Validação na tool** + instrução no prompt | `tools.py` |
| Ações com efeito colateral sem controle | **Human-in-the-loop** com `interrupt()` antes de `abrir_ticket` | `graph.py` (node `aprovacao`) |
| FAQ por palavra-chave | **RAG**: chunks por seção → embeddings → Chroma, com citação da fonte | `rag.py`, `knowledge/` |
| Memória sumia ao fechar | **SqliteSaver**: retoma a conversa por `thread_id` | `chat.py` |
| Pedidos em dicionário | **SQLite** com seed automático | `db.py` |
| "Será que piorou?" | **pytest** (fluxo, sem LLM) + **evals** no LangSmith (comportamento, com LLM) | `tests/beta/`, `evals/` |

## Arquitetura

```
START → triage ─ fora_escopo → recusar → END
           └─ demais → agent ─ sem tool → END
                          ├─ tool comum → tools → agent
                          └─ tool sensível → aprovacao ─ aprovou → tools → agent
                                                       └─ rejeitou → agent
```

## Mapa dos arquivos (ordem de leitura)

1. `knowledge/*.md` — a "base de conhecimento" (políticas da loja).
2. `config.py` — modelos, caminhos, os 2 prompts, `SENSITIVE_TOOLS`.
3. `db.py` — SQLite de pedidos e tickets.
4. `rag.py` — ingestão e busca semântica.
5. `tools.py` — tools com validação.
6. `state.py` — state customizado + schema de triagem (Pydantic).
7. `graph.py` — o grafo completo. **Arquivo central do Beta.**
8. `chat.py` — CLI com aprovação e retomada.
9. `../tests/beta/` — como testar um agente sem chamar o LLM.
10. `evals/` — dataset e avaliadores.

## Rodar

```bash
uv run python -m beta.rag                       # (opcional) reindexa as políticas
uv run python -m beta.chat                      # nova conversa
uv run python -m beta.chat --thread <id>        # retoma conversa
./scripts/verify.sh                             # gate: compila + pytest (grátis)
uv run python -m beta.evals.run_evals           # evals no LangSmith (centavos)
```

## Roteiro de experimentos

1. `Qual a capital da França?` → triagem `fora_escopo`, **agente nem é chamado** (veja no trace: só 1 chamada de LLM).
2. `Quero meu dinheiro de volta, paguei no pix` → RAG acha `reembolso.md` sem a palavra "reembolso". Resposta cita a fonte.
3. `Meu pedido 1004 está atrasado` → consulta, depois **pausa** pedindo aprovação. Aprove (`s`) e digite `tickets`.
4. Repita com outro pedido e **rejeite** (`n`) com um motivo. Veja como o agente explica ao cliente.
5. `O pedido 9999 não chegou` → não abre ticket.
6. `sair`, depois rode com `--thread <id>` e pergunte `Qual pedido eu mencionei?` → memória persistente.

## Sobre os evals (leia antes de confiar na nota)

Três avaliadores, do mais objetivo ao mais subjetivo:

- `intent_correto` e `tools_corretas`: **determinísticos**. Confiáveis.
- `correctness`: **LLM-as-judge** comparando com uma resposta de referência. Útil, mas tem limites:
  pune informação extra correta que não está na referência (falso negativo) e varia entre execuções.

Na primeira rodada (gpt-6-luna, 2026-12-18): intent 91%, tools 100%, correctness 82%→91% após corrigir
um bug do próprio harness. As falhas restantes são instrutivas:
- "dinheiro de volta" foi classificado como `reclamacao` (ambíguo — o rótulo do dataset é discutível);
- o juiz reprovou uma resposta de garantia correta porque trazia detalhe a mais.

Ajustar o dataset só para a nota subir é **gaming**. O certo é melhorar o avaliador
(ex.: julgar *groundedness* contra os documentos recuperados) — fica de exercício/Estável.

## Exercícios

- Adicione `cancelar_pedido` (sensível, só se "aguardando pagamento") e um teste para ele.
- Adicione um caso ao dataset para um bug que você encontrar, rode os evals e compare experimentos.
- Troque `OPENAI_MODEL` por outro modelo, rode os evals e compare custo × qualidade.
- Crie um avaliador de groundedness com `RAG_GROUNDEDNESS_PROMPT` do `openevals`.

## Limitações conscientes (viram o Estável)

- Um único agente faz tudo → **multi-agente** com especialistas e roteador.
- CLI → **API** (FastAPI/LangGraph Server) + **deploy** + autenticação.
- SQLite/Chroma locais → **Postgres + pgvector**.
- Sem limite de custo/latência → **monitoramento**, alertas e orçamento por conversa.
- Histórico cresce sem fim → **sumarização** do contexto.
- Guardrails só de escopo → **PII**, prompt injection e moderação.
