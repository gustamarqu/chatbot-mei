"""Orquestra o fluxo completo de uma pergunta:

histórico -> reescrita (se for acompanhamento) -> busca híbrida -> prompt -> resposta em streaming
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Collection, Iterator, Optional, Sequence

from .catalog import DOCUMENTOS, Documento
from .chunking import MAX_CHARS, OVERLAP_CHARS, Chunk, montar_chunks
from .index import _hash_arquivo, carregar_ou_construir
from .parsers import PARSER_VERSION, parse_documento
from .prompts import (
    formatar_contexto,
    prompt_sistema,
    resposta_fixa,
    turno_usuario,
)
from .retrieval import HybridRetriever, Hit
from .settings import ROOT, Settings

log = logging.getLogger(__name__)

CACHE_DIR = ROOT / ".cache"


# ---------------------------------------------------------------------------
# Chunks (com cache em disco: o parsing do IRPF leva ~10 s)
# ---------------------------------------------------------------------------
def carregar_chunks(documentos: Sequence[Documento] = DOCUMENTOS, usar_cache: bool = True) -> list[Chunk]:
    h = hashlib.sha256()
    for d in documentos:
        h.update(f"{d.id}:{_hash_arquivo(d.caminho)}".encode())
    h.update(f"|parser={PARSER_VERSION}|chunk={MAX_CHARS}/{OVERLAP_CHARS}".encode())
    arquivo = CACHE_DIR / f"chunks_{h.hexdigest()[:16]}.json"

    if usar_cache and arquivo.exists():
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
            return [Chunk(id=d["id"], texto=d["texto"], meta=d["meta"]) for d in dados]
        except Exception as erro:
            log.warning("Cache de chunks inválido (%s); refazendo.", erro)

    qas = [qa for d in documentos for qa in parse_documento(d)]
    chunks = montar_chunks(qas)
    if usar_cache:
        CACHE_DIR.mkdir(exist_ok=True)
        for antigo in CACHE_DIR.glob("chunks_*.json"):
            antigo.unlink(missing_ok=True)
        arquivo.write_text(
            json.dumps([{"id": c.id, "texto": c.texto, "meta": c.meta} for c in chunks], ensure_ascii=False),
            encoding="utf-8",
        )
    return chunks


# ---------------------------------------------------------------------------
# Motor
# ---------------------------------------------------------------------------
@dataclass
class Preparo:
    pergunta: str
    pergunta_busca: str
    hits: list[Hit] = field(default_factory=list)
    mensagens: list[tuple[str, str]] = field(default_factory=list)
    resposta_fixa: Optional[str] = None


class Motor:
    def __init__(self, settings: Settings, retriever: HybridRetriever, llm_resposta=None, llm_reescrita=None):
        self.settings = settings
        self.retriever = retriever
        self.llm_resposta = llm_resposta
        self.llm_reescrita = llm_reescrita

    # -- histórico ---------------------------------------------------------
    def _recortar_historico(self, historico: Sequence[dict]) -> list[dict]:
        limite = max(0, self.settings.max_turnos_historico) * 2
        return [m for m in historico if m.get("content")][-limite:] if limite else []

    # -- 1) preparar: busca + prompt ----------------------------------------
    def preparar(
        self,
        pergunta: str,
        historico: Sequence[dict] = (),
        doc_ids: Optional[Collection[str]] = None,
    ) -> Preparo:
        pergunta = pergunta.strip()
        fixa = resposta_fixa(pergunta)
        if fixa:
            return Preparo(pergunta, pergunta, resposta_fixa=fixa)

        recorte = self._recortar_historico(historico)
        busca = pergunta
        if recorte and self.llm_reescrita is not None:
            from .llm import reescrever_pergunta

            busca = reescrever_pergunta(self.llm_reescrita, recorte, pergunta)

        hits = self.retriever.retrieve(busca, doc_ids=doc_ids, k=self.settings.top_k)

        mensagens: list[tuple[str, str]] = [("system", prompt_sistema())]
        for m in recorte:
            texto = m["content"]
            if m["role"] == "assistant" and len(texto) > 1200:
                texto = texto[:1200] + "…"
            mensagens.append(("human" if m["role"] == "user" else "ai", texto))
        mensagens.append(("human", turno_usuario(pergunta, formatar_contexto(hits))))
        return Preparo(pergunta, busca, hits, mensagens)

    # -- 2) responder (streaming) --------------------------------------------
    def responder(self, preparo: Preparo) -> Iterator[str]:
        if preparo.resposta_fixa is not None:
            yield preparo.resposta_fixa
            return
        if self.llm_resposta is None:
            raise RuntimeError("Modelo de linguagem não configurado.")
        from .llm import transmitir

        yield from transmitir(self.llm_resposta, preparo.mensagens)


# ---------------------------------------------------------------------------
# Montagem
# ---------------------------------------------------------------------------
def carregar_motor(
    settings: Optional[Settings] = None,
    *,
    com_llm: bool = True,
    com_vetores: bool = True,
    progresso: Optional[Callable[[int, int], None]] = None,
) -> Motor:
    from .settings import carregar_ambiente

    carregar_ambiente()
    settings = settings or Settings.do_ambiente()
    chunks = carregar_chunks()

    vector_search = None
    if com_vetores:
        indice = carregar_ou_construir(settings, DOCUMENTOS, chunks, progresso)
        vector_search = indice.buscar

    retriever = HybridRetriever(
        chunks,
        vector_search,
        k=settings.top_k,
        k_candidatos=settings.k_candidatos,
        sim_minima=settings.sim_minima,
    )

    llm_resposta = llm_reescrita = None
    if com_llm:
        from .llm import criar_llm

        llm_resposta = criar_llm(settings.modelo_resposta, settings.temperatura, settings.max_tokens_resposta)
        llm_reescrita = criar_llm(settings.modelo_reescrita, 0.0, 200)
    return Motor(settings, retriever, llm_resposta, llm_reescrita)
