# Decisões

As decisões dos três estágios estão nos README de [Alfa](../alpha/README.md), [Beta](../beta/README.md) e [Estável](../stable/README.md). Aqui ficam as da página do case, da chave do visitante e da publicação ([critérios](plano.md)), de 23/12/2026.

| Decidi | Em vez de | Por quê |
|---|---|---|
| Página do case e demo no próprio FastAPI, em HTML | Um front em Next.js, como em outro case | O serviço já entregava uma página HTML. Nenhuma dependência nova, e quem clona roda um comando só. |
| Conversa ao vivo só com a chave do visitante | Uma cota paga por Igor | Escolha de Igor. A gravação atende quem não tem chave. |
| Reproduzir a sessão real que está em `docs/demo.gif` | Gerar gravações novas | É material real e já publicado. O texto foi transcrito da tela, com os mesmos tokens, custo e tempo. |
| Montar o grafo por requisição, preso ao dono e à chave | Passar a chave pela configuração do LangGraph | O LangGraph grava a configuração junto com a conversa. |
| Trocar o erro da OpenAI por um código dentro do node | Tratar só na resposta da API | A OpenAI repete a chave na mensagem, e o LangGraph grava no banco o erro do node que falhou. |
| Mascarar dados pessoais também na entrada da API | Só no guardrail do grafo | O LangGraph grava a entrada antes do primeiro node. O CPF saía da conversa, mas ficava no banco. |
| Pôr o dono dentro do identificador da conversa | Conferir o dono em cada rota | Esquecer a conferência em uma rota abriria a conversa de outro. |
| `STABLE_API_KEY` sem valor padrão | Manter `dev-key` | Uma cópia publicada sem trocar o valor gastaria a chave do dono. |
| Dividir um projeto do Supabase com outro case, com um usuário que só alcança o schema `suporte` | Um projeto só para este case | O plano grátis permite dois projetos ativos, e Igor já usa os dois. O usuário restrito impede que um case leia o banco do outro |
| Índice das políticas em memória para o visitante | pgvector no Supabase | São poucos trechos, iguais para todos. Dispensa uma extensão, duas tabelas e uma chave de Igor no servidor. O pgvector segue no caminho com `X-API-Key`. |
| Tabelas em um arquivo SQL, rodado por uma pessoa | O serviço criar as tabelas ao abrir | Igor vê o que será criado antes de criar. |
| Tirar o Chroma do Beta | Esperar a correção | `chromadb` 1.5.9 e `orjson` 3.13.0, os mais novos, têm falhas críticas sem correção. O índice do LangChain em arquivo faz o mesmo para estes textos e remove 36 pacotes. |

## O que os testes acharam

- **A chave ficava no banco.** Antes da troca do erro, uma chave recusada aparecia na tabela `checkpoint_writes`, dentro da mensagem da OpenAI.
- **O `/tickets` mostrava os chamados de todos.** Agora não existe consulta de chamado sem dono.

## Publicação, em 23/12/2026

- **No ar em [case-ai-customer-support.vercel.app](https://case-ai-customer-support.vercel.app/pt).** Igor testou a conversa com uma chave real, a aprovação do chamado e o isolamento em uma janela anônima.
- **O primeiro deploy não conectava ao banco.** O `/health` dizia que estava tudo certo, porque só vê se as variáveis existem. Quem confirma a conexão é o `/manutencao`, e o `stable/conferir_banco.py` confere o endereço antes do deploy.

## Ainda não verificado

- O índice do Beta com embeddings reais. O teste usa vetores falsos.
