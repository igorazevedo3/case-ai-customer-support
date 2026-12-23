# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Servidor que imita a OpenAI nesta máquina: grátis e determinístico.

Serve para testar o caminho inteiro da chave com o cliente real da OpenAI. Uma chave
com "ruim" no nome é recusada, e o erro repete a chave, como a OpenAI de verdade faz.

Para testar a demo no navegador, sem gastar:
    uv run python -m tests.stable.openai_falsa 8790
    OPENAI_BASE_URL=http://127.0.0.1:8790/v1 uv run uvicorn stable.api.main:app
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _decidir(mensagens: list[dict]) -> dict:
    """O que o "modelo" responde: {"texto": ...} ou {"tool": nome, "args": {...}}."""
    sistema, ultima = mensagens[0]["content"], mensagens[-1]
    if sistema.startswith("Você classifica"):
        texto = ultima["content"].lower()
        intencao = "reclamacao" if "atras" in texto else "politica" if "reembolso" in texto else "pedido"
        return {"texto": json.dumps({"intent": intencao, "justificativa": "teste"})}
    sistema = str(sistema)
    if "especialista em POLÍTICAS" in sistema:
        if ultima["role"] == "tool":
            return {"texto": "O valor volta para a mesma chave Pix. [reembolso.md]"}
        return {"tool": "buscar_politicas", "args": {"pergunta": "reembolso no Pix"}}
    if "especialista em RECLAMAÇÕES" in sistema:
        if ultima["role"] == "tool":
            return {"texto": f"Certo. **{ultima['content'][:60]}**"}
        return {"tool": "abrir_ticket", "args": {"pedido_id": "1004", "motivo": "Pedido atrasado"}}
    if ultima["role"] == "tool":
        return {"texto": "O pedido 1002 está **em transporte**."}
    return {"tool": "consultar_pedido", "args": {"pedido_id": "1002"}}


class OpenAIFalsa(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, porta: int = 0):
        super().__init__(("127.0.0.1", porta), _Rede)
        self.chaves: list[str] = []  # uma por chamada
        self.recusar_embeddings = False

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/v1"


class _Rede(BaseHTTPRequestHandler):
    server: OpenAIFalsa

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        chave = self.headers["Authorization"].removeprefix("Bearer ")
        self.server.chaves.append(chave)
        embeddings = self.path.endswith("/embeddings")
        if "ruim" in chave or (embeddings and self.server.recusar_embeddings):
            erro = {"message": f"Incorrect API key provided: {chave}", "code": "invalid_api_key", "type": "x"}
            return self._json(401, {"error": erro})
        if embeddings:
            textos = corpo["input"] if isinstance(corpo["input"], list) else [corpo["input"]]
            dados = [{"object": "embedding", "index": i, "embedding": [1.0, len(str(t)) / 1000]} for i, t in enumerate(textos)]
            return self._json(200, {"object": "list", "model": "e", "data": dados, "usage": {"prompt_tokens": 1, "total_tokens": 1}})
        self._responder(corpo) if self.path.endswith("/responses") else self._completar(corpo)

    def _completar(self, corpo: dict):
        """API Chat Completions: é por ela que o router pede a resposta estruturada."""
        base = {"id": "c", "created": 0, "model": corpo["model"]}
        texto = _decidir(corpo["messages"])["texto"]
        uso = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}
        if not corpo.get("stream"):
            escolha = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": texto}}
            return self._json(200, {**base, "object": "chat.completion", "choices": [escolha], "usage": uso})
        base["object"] = "chat.completion.chunk"
        self._fluxo(
            {**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": texto}, "finish_reason": None}]},
            {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
            {**base, "choices": [], "usage": uso},
        )

    def _responder(self, corpo: dict):
        """API Responses: é por ela que os especialistas chamam ferramentas."""
        mensagens = [
            {"role": "tool", "content": m["output"]} if m["type"] == "function_call_output" else m
            for m in corpo["input"]
        ]
        decisao = _decidir(mensagens)
        if "tool" in decisao:
            args = json.dumps(decisao["args"], ensure_ascii=False)
            item = {"type": "function_call", "id": "fc_1", "call_id": f"call_{len(self.server.chaves)}", "name": decisao["tool"], "arguments": args}
            vazio, delta = {**item, "arguments": ""}, "function_call_arguments"
        else:
            args = decisao["texto"]
            item = {"type": "message", "id": "msg_1", "role": "assistant", "content": [{"type": "output_text", "text": args, "annotations": []}]}
            vazio, delta = {**item, "content": []}, "output_text"
        item["status"] = "completed"
        # Ids únicos, como os da OpenAI: o LangGraph troca a mensagem que tiver o mesmo id.
        vez = len(self.server.chaves)
        final = {
            "id": f"resp_{vez}", "object": "response", "created_at": 0, "model": corpo["model"], "status": "completed",
            "output": [item], "parallel_tool_calls": False, "tool_choice": "auto", "tools": [],
            "usage": {
                "input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0},
            },
        }
        if not corpo.get("stream"):
            return self._json(200, final)
        lugar = {"output_index": 0, "item_id": item["id"], "content_index": 0}
        eventos = [
            {"type": "response.created", "response": {**final, "output": [], "status": "in_progress", "usage": None}},
            {"type": "response.output_item.added", "output_index": 0, "item": {**vazio, "status": "in_progress"}},
            {"type": f"response.{delta}.delta", "delta": args, "logprobs": [], **lugar},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": final},
        ]
        self._fluxo(*({**e, "sequence_number": i} for i, e in enumerate(eventos)))

    def _fluxo(self, *partes: dict):
        self._enviar(200, "text/event-stream", "".join(f"data: {json.dumps(p)}\n\n" for p in partes) + "data: [DONE]\n\n")

    def _json(self, codigo: int, corpo: dict):
        self._enviar(codigo, "application/json", json.dumps(corpo))

    def _enviar(self, codigo: int, tipo: str, texto: str):
        dados = texto.encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    servidor = OpenAIFalsa(int(sys.argv[1]) if len(sys.argv) > 1 else 8790)
    print("OpenAI falsa em", servidor.url, flush=True)
    servidor.serve_forever()
