"""Configurações do projeto, lidas de variáveis de ambiente (.env) ou, no deploy
do Streamlit Cloud, de st.secrets. Nada sensível fica no código."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_SEGREDOS = ("GROQ_API_KEY",)


def carregar_ambiente() -> None:
    """Carrega .env e, se existir, st.secrets (sem sobrescrever o que já está definido)."""
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:  # python-dotenv é opcional
        pass
    try:
        import streamlit as st

        for nome in _SEGREDOS:
            if not os.getenv(nome) and nome in st.secrets:
                os.environ[nome] = str(st.secrets[nome])
    except Exception:  # sem arquivo de secrets ou fora do Streamlit
        pass
    os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")   # desliga telemetria do Chroma


def _txt(nome: str, padrao: str) -> str:
    valor = os.getenv(nome)
    return valor.strip() if valor and valor.strip() else padrao


def _num(nome: str, padrao: float) -> float:
    try:
        return float(os.getenv(nome, "").replace(",", "."))
    except ValueError:
        return padrao


@dataclass(frozen=True)
class Settings:
    # Modelos de linguagem (Groq)
    modelo_resposta: str = "openai/gpt-oss-120b"
    modelo_reescrita: str = "llama-3.1-8b-instant"
    temperatura: float = 0.0
    max_tokens_resposta: int = 1500

    # Embeddings (multilíngue: os documentos são em português)
    modelo_embeddings: str = "intfloat/multilingual-e5-small"

    # Recuperação
    top_k: int = 8
    k_candidatos: int = 30
    sim_minima: float = 0.0          # 0 = desligado; ajuste após rodar scripts/evaluate.py
    max_turnos_historico: int = 3    # pares pergunta/resposta enviados ao modelo

    # Índice vetorial
    diretorio_indice: Path = ROOT / "chroma_db"
    colecao: str = "mei_docs"

    @classmethod
    def do_ambiente(cls) -> "Settings":
        base = cls()
        return cls(
            modelo_resposta=_txt("LLM_MODEL", base.modelo_resposta),
            modelo_reescrita=_txt("LLM_REWRITE_MODEL", base.modelo_reescrita),
            temperatura=_num("LLM_TEMPERATURE", base.temperatura),
            max_tokens_resposta=int(_num("LLM_MAX_TOKENS", base.max_tokens_resposta)),
            modelo_embeddings=_txt("EMBEDDING_MODEL", base.modelo_embeddings),
            top_k=int(_num("TOP_K", base.top_k)),
            k_candidatos=int(_num("K_CANDIDATES", base.k_candidatos)),
            sim_minima=_num("MIN_SIMILARITY", base.sim_minima),
            max_turnos_historico=int(_num("HISTORY_TURNS", base.max_turnos_historico)),
            diretorio_indice=Path(_txt("INDEX_DIR", str(base.diretorio_indice))),
        )
