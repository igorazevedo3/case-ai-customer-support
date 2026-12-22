# Alfa — o 80/20 de um agente

> **Case de estudo** idealizado e conduzido por [Igor Vaz](https://github.com/igorazevedo3), com código desenvolvido
> com apoio de IA (Claude Code). Projeto educacional: a Lojinha Pixel, seus pedidos e políticas são fictícios.
> Visão geral em inglês no [README principal](../README.md).

## Mapa dos arquivos (leia nesta ordem)

1. `data.py` — dados fictícios (pedidos, FAQ). Nada de IA aqui.
2. `tools.py` — funções que o agente pode chamar. **Docstring = prompt.**
3. `config.py` — modelo e system prompt (compartilhados).
4. `agent_high.py` — o agente em 1 chamada (`create_agent`).
5. `agent_graph.py` — o MESMO agente montado à mão (`StateGraph`).
6. `chat.py` — loop de conversa no terminal, com memória.

## Os 6 conceitos do Alfa

| Conceito | O que é | Onde ver |
|---|---|---|
| **Chat model** | Cliente do LLM. Recebe mensagens, devolve uma mensagem. | `init_chat_model` em `agent_graph.py` |
| **Tool calling** | O LLM não executa nada; ele *pede* `{"name", "args"}` e o seu código executa. | `tools.py`, `ToolNode` |
| **Loop ReAct** | model → (tem tool_call?) → tools → model … até responder em texto. | `agent_graph.py` (edges) |
| **State** | Dados que fluem no grafo. Aqui: só `messages`. | `MessagesState` |
| **Memória curta** | Checkpointer salva o state por `thread_id`. | `InMemorySaver` em `chat.py` |
| **Tracing** | Cada passo vira um trace no LangSmith. | `.env` → smith.langchain.com |

## Experimentos sugeridos

Rode `uv run python -m alpha.chat` e teste:

1. `Qual o status do pedido 1002?` → 1 tool call.
2. `E quando chega?` → **memória**: ele sabe que "ele" é o 1002, sem nova tool call (talvez).
3. `Como funciona a troca?` → `buscar_faq`.
4. `Meu pedido 1004 está atrasado e preciso dele urgente` → consulta + abre ticket (2 tools em sequência).
5. `Qual a capital da França?` → fora do escopo: observe como o system prompt influencia.
6. Digite `nova` e pergunte `E quando chega?` → sem memória da conversa anterior.

Depois, abra o trace de cada um no LangSmith e veja: quantas chamadas ao LLM, tokens, latência, o que exatamente foi enviado.

## Exercícios (para fixar)

- Rode com `--graph` e confirme que o comportamento é igual.
- Apague a docstring de `buscar_faq` e veja o agente parar de usá-la bem.
- Crie uma tool `cancelar_pedido` (só se status for "aguardando pagamento").
- No LangGraph Studio (`uv run langgraph dev`), compare o desenho de `alpha_high` e `alpha_graph`.

## Limitações conscientes (viram o Beta)

- FAQ por palavra-chave → **RAG** com busca semântica.
- `abrir_ticket` executa sem confirmação → **human-in-the-loop** (`interrupt`).
- Memória em RAM → **checkpointer persistente** (SQLite/Postgres).
- Nenhum teste de qualidade → **evals** com dataset no LangSmith.
- Respostas em texto livre → **structured output** onde fizer sentido.
