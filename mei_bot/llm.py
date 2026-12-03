"""Acesso ao modelo de linguagem (Groq via LangChain)."""

from __future__ import annotations

import logging
import re
from typing import Iterator, Optional, Sequence

from .prompts import REESCRITA_PROMPT, historico_texto

log = logging.getLogger(__name__)


def criar_llm(modelo: str, temperatura: float = 0.0, max_tokens: Optional[int] = None):
    """A chave vem da variável de ambiente GROQ_API_KEY (ver .env.example)."""
    from langchain_groq import ChatGroq

    kwargs = {"model": modelo, "temperature": temperatura}
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    return ChatGroq(**kwargs)


def _texto(conteudo) -> str:
    if isinstance(conteudo, str):
        return conteudo
    if isinstance(conteudo, list):  # alguns modelos devolvem blocos
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in conteudo)
    return str(conteudo or "")


def reescrever_pergunta(llm, historico: Sequence[dict], pergunta: str) -> str:
    """Transforma perguntas de acompanhamento ("e se eu recusar?") em perguntas
    autônomas para a busca. Em qualquer falha, devolve a pergunta original."""
    if not historico:
        return pergunta
    try:
        prompt = REESCRITA_PROMPT.format(historico=historico_texto(historico[-6:]), pergunta=pergunta)
        saida = _texto(llm.invoke(prompt).content).strip()
        saida = re.sub(r"^(pergunta reescrita:)\s*", "", saida, flags=re.IGNORECASE)
        saida = saida.splitlines()[0].strip().strip('"“”') if saida else ""
        if 5 <= len(saida) <= 3 * len(pergunta) + 300:
            return saida
    except Exception as erro:  # a reescrita é só uma melhoria; nunca deve derrubar o chat
        log.warning("Falha ao reescrever a pergunta: %s", erro)
    return pergunta


def transmitir(llm, mensagens: Sequence[tuple[str, str]]) -> Iterator[str]:
    """Gera a resposta aos poucos (streaming)."""
    for pedaco in llm.stream(list(mensagens)):
        texto = _texto(pedaco.content)
        if texto:
            yield texto


def mensagem_de_erro(erro: Exception) -> str:
    """Traduz erros comuns da API em mensagens que o usuário entende."""
    nome = type(erro).__name__.lower()
    texto = str(erro).lower()
    if "ratelimit" in nome or "rate limit" in texto or "429" in texto:
        return "O serviço de IA está com muitas requisições no momento. Aguarde alguns segundos e tente de novo."
    if "authentication" in nome or "invalid api key" in texto or "401" in texto:
        return "A chave da API (GROQ_API_KEY) está ausente ou inválida. Verifique a configuração."
    if "timeout" in nome or "timed out" in texto or "connection" in nome:
        return "Não consegui falar com o serviço de IA. Verifique a conexão e tente novamente."
    return "Ocorreu um erro ao gerar a resposta. Tente novamente em instantes."
