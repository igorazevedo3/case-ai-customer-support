# Plano: página do case, chave do visitante e publicação

Congelado em 23/12/2026, antes do código. As decisões e os desvios ficam em [decisoes.md](decisoes.md).

**Objetivo:** quem abre o endereço entende a proposta, sabe como avaliar e pode conversar com o agente usando a própria chave da OpenAI. Mesmo roteiro dos outros cases da IAMV.

| ID | Critério de aceite | Verificação |
|---|---|---|
| AC01 | O endereço principal abre a página do case, em português e inglês. A demo fica em `/demo`. | Teste das rotas e percurso no navegador, no computador e no celular. |
| AC02 | A demo mostra uma conversa gravada, sem chave e sem chamar o LLM. A gravação é real e tem origem identificada. | Teste que compara a página com o arquivo da gravação. |
| AC03 | A chave do visitante não vai para o banco, o log, o LangSmith, o ticket nem a tela, mesmo quando a OpenAI a repete na mensagem de erro. | Servidor falso que devolve a chave no erro, e busca pela chave em todas as tabelas do Postgres. |
| AC04 | Uma conversa que começa com a chave do visitante nunca usa outra, mesmo com `OPENAI_API_KEY` no servidor. | Servidor falso registra a chave de cada chamada. |
| AC05 | Um visitante não lê, lista nem altera conversa ou ticket de outro. | Dois visitantes no mesmo servidor, em memória e no Postgres. |
| AC06 | O que é de visitante some depois de 24 horas, e há teto de conversas por pessoa e por dia. | Teste do vencimento e do teto. |
| AC07 | Os números da página saem dos arquivos do repositório. | Teste que compara a página com a tabela de `stable/README.md`. |
| AC08 | Pronto para Vercel e Supabase, sem criar nada neles. As tabelas ficam em um arquivo SQL que o Igor executa. | SQL aplicado em um Postgres local vazio, com o serviço rodando sem permissão de criar tabela. |
| AC09 | As falhas críticas de `chromadb` e `orjson` saem do projeto. | Nenhum dos dois no `uv.lock`. |
| AC10 | `README.md` em inglês e `README.pt.md` em português, com guia por perfil, chave, uso local, adaptação e marca. | Teste dos links internos e leitura. |
| AC11 | `./scripts/verify.sh` e CI verdes. | Execução. |

**Fora do escopo:** traduzir a demo, mudar prompts, modelo ou grafo, rodar evals de novo, publicar.
