# Estável — arquitetura de produção

> **Case de estudo** idealizado e conduzido por [Igor Vaz](https://github.com/igorazevedo3), com código desenvolvido
> com apoio de IA (Claude Code). Projeto educacional: a Lojinha Pixel, seus pedidos e políticas são fictícios.
> Visão geral no [README principal](../README.pt.md).

O agente de suporte vira um **serviço**: vários agentes especialistas atrás de um router,
API HTTP com streaming, chat web, Postgres/pgvector, guardrails, métricas de custo e CI.

## Arquitetura

```
 cliente ─▶ chat web / HTTP ─▶ FastAPI (chave do visitante ou API key, SSE)
                                   │
                                   ▼
             ┌───────────┐ injection ─▶ bloquear ─▶ END
   START ──▶ │ guardrail │  (mascara CPF, e-mail, cartão, telefone)
             └───────────┘
                   ▼
             ┌───────────┐ fora_escopo ─▶ recusar ─▶ END
             │  router   │ saudacao    ─▶ saudar  ─▶ END
             └───────────┘
        pedido │  politica │  reclamacao │
               ▼           ▼             ▼
         [pedidos]   [politicas]   [reclamacoes]     ← subgrafos com prompt e tools próprios
         consultar   buscar        consultar, buscar, abrir_ticket (com aprovação humana)

 Infra: Postgres = pedidos + tickets + embeddings (pgvector) + checkpoints
```

## O que mudou do Beta (e por quê)

| Tema | Beta | Estável | Por quê |
|---|---|---|---|
| Agentes | 1 agente com todas as tools | Router + 3 especialistas (subgrafos) | Prompts curtos e focados; tools isoladas por agente (o de políticas não pode abrir ticket) |
| Interface | CLI | API FastAPI com SSE + chat web | Integra com qualquer front, app ou outro sistema |
| Dados | SQLite + índice local (arquivos) | Postgres + pgvector (1 banco) | Concorrência, backup, um lugar só para operar |
| Infra trocável | Acoplada | `Store` + `VectorStore` + `runtime.py` | Mesmo código em memória (dev/testes) e Postgres (prod) |
| Acesso | Uma pessoa, no terminal | Cada visita com a própria chave, as próprias conversas e os próprios tickets | Quem testa paga o próprio uso, e ninguém vê a conversa de outro |
| Guardrails | Só escopo (LLM) | + regex de PII e injection antes de qualquer LLM | Dado pessoal não chega ao modelo nem ao banco |
| Observabilidade | Só LangSmith | + tokens, US$ e latência por turno (API + log JSON) | Custo por atendimento é métrica de produto |
| Qualidade | pytest + evals | + integração com Postgres real no CI + build Docker | Garante que o que roda em prod foi testado |

## Mapa dos arquivos (ordem de leitura)

1. `config.py` — tudo configurável por ambiente (backend, banco, API key, preços).
2. `store.py` — padrão Repository: `MemoryStore` e `PostgresStore` com a mesma interface.
3. `tools.py` — tools criadas por fábrica, recebendo store e vector store (injeção de dependência).
4. `guardrails.py` — regex de PII e prompt injection.
5. `agents/prompts.py` e `agents/specialist.py` — um subgrafo por especialista.
6. `graph.py` — grafo principal. **Arquivo central do Estável.**
7. `runtime.py` — monta tudo para `memory` ou `postgres`, com o grafo preso ao dono e à chave de quem pede.
8. `observability.py` — tokens, custo e latência por turno.
9. `identidade.py` e `visitante.py` — quem é a visita e como a chave dela é usada sem ser gravada.
10. `api/main.py` — API e quem pode ver o quê. `api/paginas.py` e `api/static/` — página do case e demo.
11. `schema.sql` — todas as tabelas, para colar no Supabase. `usuario.sql` cria o usuário restrito da demo.
12. `../tests/stable/` — unidade (fakes), API (TestClient) e integração (Postgres, só no CI).

## Rodar

```bash
# Desenvolvimento, sem infraestrutura (backend em memória):
uv run uvicorn stable.api.main:app --reload
#   Case:    http://127.0.0.1:8000/pt
#   Demo:    http://127.0.0.1:8000/demo   (a chave da OpenAI é digitada na tela)
#   Swagger: http://127.0.0.1:8000/docs

# Produção local com Postgres (precisa de Docker):
docker compose up --build

# Qualidade:
./scripts/verify.sh                       # compila + testes (integração Postgres só com STABLE_PG_TESTS=1)
uv run python -m stable.evals.run_evals   # evals no LangSmith (centavos)
```

No VPS, acesse a API pelo mesmo túnel SSH do Studio, trocando a porta:
`ssh -N -L 8000:127.0.0.1:8000 igor@<vps>`.

### Exemplo de uso da API

Para outro sistema chamar a API com a sua chave da OpenAI, defina `OPENAI_API_KEY` e `STABLE_API_KEY` no `.env`.
Sem `STABLE_API_KEY`, esse caminho fica fechado.

```bash
curl -N http://127.0.0.1:8000/chat -H "X-API-Key: $STABLE_API_KEY" -H 'Content-Type: application/json' \
  -d '{"message": "Meu pedido 1004 está atrasado", "thread_id": "demo"}'
# ... eventos SSE: step, token, interrupt (aprovação pendente), done (métricas)

curl -N http://127.0.0.1:8000/chat/demo/decisao -H "X-API-Key: $STABLE_API_KEY" -H 'Content-Type: application/json' \
  -d '{"decisao": "editar", "args": {"motivo": "atraso de 8 dias"}}'
```

## Evals: Beta x Estável (mesmo dataset, 2026-12-18, gpt-6-luna)

| Métrica | Beta | Estável v1 | Estável (após correção) |
|---|---|---|---|
| intent_correto | 92% | 92% | 92% |
| tools_corretas | 100% | 84% | 96% |
| correctness | 80% | 68% | 88% |
| groundedness | 80% | 88% | 89% |

**A lição mais importante do Estável:** a primeira versão multi-agente **piorou**. No Beta, um
agente único com todas as tools absorvia erros do classificador. No Estável, uma dúvida
("posso trocar com defeito?") roteada como reclamação caía num especialista **sem acesso às
políticas**. Isolar tools aumenta o custo de um roteamento errado. Os evals detectaram isso;
a correção foi dar `buscar_politicas` ao especialista de reclamações. (Parte da queda era um
bug no harness: pausa dentro de subgrafo esconde as mensagens do especialista no estado do pai.)

Números de uma rodada cada: há variação entre execuções. Compare tendências, não décimos.

## Decisões e limitações conscientes

- **Guardrails por regex**: pegam o óbvio. Injection sofisticada pede classificador dedicado;
  PII em formato livre (nome, endereço) pede NER (ex.: Presidio).
- **Visita sem login**: um cookie assinado, válido por 24 horas, separa um visitante do outro. Cliente de verdade pede login (OAuth/JWT).
- **API key única** para sistemas: suficiente para serviço interno.
- **Falha depois da aprovação**: se a chave falhar logo após aprovar, o ticket já existe e a resposta não chega. Resolver pede uma etapa que retome só a resposta.
- **Sumarização**: o histórico ainda é só cortado por orçamento de tokens.
- **Orçamento por conversa**: o custo é medido, mas não há limite que interrompa a conversa.

## Exercícios

- Rode `docker compose up` (com Docker liberado) e use o chat com Postgres de verdade.
- Implemente orçamento por conversa: se `cost_usd` acumulado passar de X, transfira para humano.
- Troque o guardrail de injection por um classificador LLM barato e compare nos evals.
- Adicione um especialista novo (ex.: "trocas") e veja o que acontece com `intent_correto`.
