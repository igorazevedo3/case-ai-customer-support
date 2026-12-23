# Beta — o agente que o mercado pede

> **Case de estudo** idealizado e conduzido por [Igor Vaz](https://github.com/igorazevedo3), com código desenvolvido
> com apoio de IA (Claude Code). Projeto educacional: a Lojinha Pixel, seus pedidos e políticas são fictícios.
> Visão geral em inglês no [README principal](../README.md).

Mesmo agente de suporte do Alfa, agora com as peças que separam um protótipo
de algo confiável: **triagem/guardrail, RAG, aprovação humana, memória
persistente, testes e evals**.

## O que mudou (e por quê)

| Problema visto no Alfa | Solução no Beta | Onde |
|---|---|---|
| Respondia "capital da França" | Node `triage` com **structured output** classifica a intenção; fora do escopo vai para resposta fixa | `state.py`, `graph.py` |
| Abriu ticket para pedido 9999 (inexistente) | **Validação na tool** + instrução no prompt | `tools.py` |
| Ações com efeito colateral sem controle | **Human-in-the-loop** com `interrupt()` antes de `abrir_ticket`: aprovar, editar ou rejeitar | `graph.py` (node `aprovacao`) |
| Histórico inteiro ia ao LLM a cada turno | **Orçamento de contexto** com `trim_messages` (o checkpointer guarda tudo; só o envio é cortado) | `graph.py` (`recent_history`) |
| FAQ por palavra-chave | **RAG**: chunks por seção → embeddings → índice local, com citação da fonte | `rag.py`, `knowledge/` |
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
3. `Meu pedido 1004 está atrasado` → consulta, depois **pausa** pedindo aprovação. Aprove (`a`) e digite `tickets`.
4. Repita e escolha **editar** (`e`): mude o motivo antes de executar. Depois repita e **rejeite** (`r`) com um motivo.
5. `O pedido 9999 não chegou` → não abre ticket.
6. `sair`, depois rode com `--thread <id>` e pergunte `Qual pedido eu mencionei?` → memória persistente.

## Aprovação humana no Studio

Quando o grafo pausa no node `aprovacao`, retome com um destes JSONs:

```json
{"decisao": "aprovar"}
{"decisao": "editar", "args": {"motivo": "atraso > 7 dias, prioridade alta"}}
{"decisao": "rejeitar", "motivo": "cliente já foi atendido por telefone"}
```

Qualquer outro formato é tratado como rejeição (*fail closed*: na dúvida, não executa).

## Sobre os evals (leia antes de confiar na nota)

25 casos (incluindo conversas multi-turno) e quatro avaliadores, do mais objetivo ao mais subjetivo:

- `intent_correto` e `tools_corretas`: **determinísticos**. Confiáveis.
- `correctness`: LLM-as-judge contra uma resposta de referência. Pune informação extra correta (falso negativo).
- `groundedness`: LLM-as-judge contra os trechos que o RAG recuperou + o que o cliente disse.
  Só vale para casos que usaram `buscar_politicas` (os demais ficam fora da média).

Rodada de 2026-12-18 (gpt-6-luna): intent 92%, tools 100%, correctness 80%, groundedness 80%.

Como ler as falhas — elas caem em 4 tipos, e só um é "culpa do agente":

| Tipo | Exemplo | Ação certa |
|---|---|---|
| Agente/RAG | Resposta de reembolso Pix sem o prazo de 10 dias: o prazo está em outro chunk (`## Prazo`) | Melhorar chunking/recuperação |
| Agente | Boleto vencido: supôs um reembolso que ninguém perguntou | Ajustar prompt + caso no dataset |
| Dataset | Referência exigia algo que não estava nos docs (corrigido) | Corrigir a referência |
| Juiz | Juiz sem ver o resultado das tools acusa "valor inventado" | Dar ao juiz o contexto certo |
| Taxonomia | "Dinheiro de volta" vira `reclamacao` em vez de `politica` | Rever as intenções |

Ajustar o dataset só para a nota subir é **gaming**. Corrigir uma referência errada ou um juiz cego não é.

## Exercícios

- Adicione `cancelar_pedido` (sensível, só se "aguardando pagamento") e um teste para ele.
- Adicione um caso ao dataset para um bug que você encontrar, rode os evals e compare experimentos.
- Troque `OPENAI_MODEL` por outro modelo, rode os evals e compare custo × qualidade.
- Resolva a falha do prazo de reembolso: aumente `k` na busca **ou** inclua o prazo em cada chunk. Rode os evals e compare os experimentos.
- Dê ao juiz de `correctness` os resultados das tools e veja quantos falsos negativos somem.

## Limitações conscientes (viram o Estável)

- Um único agente faz tudo → **multi-agente** com especialistas e roteador.
- CLI → **API** (FastAPI/LangGraph Server) + **deploy** + autenticação.
- SQLite e índice locais → **Postgres + pgvector**.
- Sem limite de custo/latência → **monitoramento**, alertas e orçamento por conversa.
- Histórico só é cortado → **sumarização** das mensagens antigas (não perde fatos do começo da conversa).
- Guardrails só de escopo → **PII**, prompt injection e moderação.
