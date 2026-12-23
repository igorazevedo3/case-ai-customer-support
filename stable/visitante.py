# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""A chave da OpenAI de quem visita a demo: usada em um turno e nunca gravada.

O cuidado principal está nos ERROS. A OpenAI repete parte da chave na mensagem
de erro, e o LangGraph grava no checkpoint o erro de um node que falha. Por isso
a exceção original é trocada aqui, antes de sair do node: segue só um código.
"""

import logging
import re
from threading import Lock

import openai
from langchain_core.exceptions import ModelAPIError
from langchain_core.vectorstores import InMemoryVectorStore

from stable import rag

logger = logging.getLogger("stable.openai")
FORMATO = re.compile(r"sk-[A-Za-z0-9_-]{16,300}")


class FalhaDaOpenAI(Exception):
    """Leva só um código fixo, seguro para mostrar, registrar e gravar."""

    def __init__(self, codigo: str):
        self.codigo = codigo
        super().__init__(codigo)


def _codigo(erro: Exception) -> str:
    """Traduz o erro para um código e registra só o tipo."""
    logger.warning("a chamada à OpenAI falhou: %s", type(erro).__name__)
    if isinstance(erro, openai.AuthenticationError):
        return "chave_recusada"
    if isinstance(erro, (openai.PermissionDeniedError, openai.NotFoundError)):
        return "chave_sem_acesso"
    if isinstance(erro, openai.RateLimitError):
        return "chave_sem_credito"
    if isinstance(erro, (openai.APIConnectionError, openai.InternalServerError, ModelAPIError)):
        return "openai_fora"
    return "falha"


class ModeloSeguro:
    """Envolve o chat model e troca o erro da OpenAI por `FalhaDaOpenAI`."""

    def __init__(self, modelo):
        self._modelo = modelo

    def with_structured_output(self, schema):
        return ModeloSeguro(self._modelo.with_structured_output(schema))

    def bind_tools(self, tools):
        return ModeloSeguro(self._modelo.bind_tools(tools))

    def invoke(self, mensagens):
        try:
            return self._modelo.invoke(mensagens)
        except Exception as erro:  # qualquer um: a mensagem original não pode ir para o banco
            codigo = _codigo(erro)
        raise FalhaDaOpenAI(codigo)  # fora do `except`: não carrega o erro original


class PoliticasDoVisitante:
    """Busca nas políticas com a chave do visitante, sem depender de índice no banco.

    Os vetores das políticas são os mesmos para todos e não têm nada do visitante.
    A primeira busca do processo os calcula, e as seguintes só calculam a pergunta.
    """

    def __init__(self, embeddings, vetores: dict, trava: Lock):
        self._indice = InMemoryVectorStore(embeddings)
        self._vetores = vetores
        self._trava = trava

    def similarity_search(self, pergunta: str, k: int = 4):
        try:
            with self._trava:
                if not self._vetores:
                    rag.ingest(self._indice)
                    self._vetores.update(self._indice.store)
            self._indice.store = self._vetores
            return self._indice.similarity_search(pergunta, k=k)
        except Exception as erro:  # qualquer um: a mensagem original não pode ir para o banco
            codigo = _codigo(erro)
        raise FalhaDaOpenAI(codigo)
