"""Índice vetorial persistente (Chroma).

- Embeddings multilíngues (os documentos são em português).
- O índice fica em disco (chroma_db/) e só é reconstruído quando algo muda:
  conteúdo dos PDFs, regras de parsing, modelo de embeddings ou tamanho dos chunks.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from pathlib import Path
from typing import Callable, Collection, Optional, Sequence

from .catalog import Documento
from .chunking import MAX_CHARS, OVERLAP_CHARS, Chunk
from .parsers import PARSER_VERSION
from .settings import Settings

log = logging.getLogger(__name__)

Progresso = Callable[[int, int], None]


def _hash_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def impressao_digital(settings: Settings, documentos: Sequence[Documento]) -> str:
    h = hashlib.sha256()
    for d in documentos:
        h.update(f"{d.id}:{_hash_arquivo(d.caminho)}".encode())
    h.update(f"|parser={PARSER_VERSION}|emb={settings.modelo_embeddings}|chunk={MAX_CHARS}/{OVERLAP_CHARS}".encode())
    return h.hexdigest()


def criar_embeddings(modelo: str):
    """Embeddings da Hugging Face. Modelos E5 exigem os prefixos 'query:' e 'passage:'."""
    from langchain_huggingface import HuggingFaceEmbeddings

    if "e5" not in modelo.lower():
        return HuggingFaceEmbeddings(
            model_name=modelo,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )

    class _E5Embeddings(HuggingFaceEmbeddings):
        def embed_documents(self, texts):  # type: ignore[override]
            return super().embed_documents([f"passage: {t}" for t in texts])

        def embed_query(self, text):  # type: ignore[override]
            return super().embed_query(f"query: {text}")

    return _E5Embeddings(
        model_name=modelo,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )


class IndiceVetorial:
    """Envolve o Chroma e expõe a função de busca usada pelo HybridRetriever."""

    def __init__(self, store) -> None:
        self.store = store

    def buscar(self, consulta: str, k: int, doc_ids: Optional[Collection[str]] = None) -> list[tuple[str, float]]:
        filtro = None
        if doc_ids is not None:
            ids = list(doc_ids)
            if not ids:
                return []
            filtro = {"doc_id": ids[0]} if len(ids) == 1 else {"doc_id": {"$in": ids}}
        resultados = self.store.similarity_search_with_score(consulta, k=k, filter=filtro)
        # Com a métrica "cosine" o Chroma devolve distância = 1 - similaridade.
        return [(doc.metadata["chunk_id"], max(0.0, 1.0 - float(dist))) for doc, dist in resultados]


def _abrir_store(settings: Settings, embeddings):
    from langchain_chroma import Chroma

    settings.diretorio_indice.mkdir(parents=True, exist_ok=True)
    return Chroma(
        collection_name=settings.colecao,
        embedding_function=embeddings,
        persist_directory=str(settings.diretorio_indice),
        collection_metadata={"hnsw:space": "cosine"},
    )


def carregar_ou_construir(
    settings: Settings,
    documentos: Sequence[Documento],
    chunks: Sequence[Chunk],
    progresso: Optional[Progresso] = None,
    lote: int = 64,
) -> IndiceVetorial:
    """Reaproveita o índice em disco se nada mudou; caso contrário, reconstrói."""
    manifesto_path = settings.diretorio_indice / "manifest.json"
    digital = impressao_digital(settings, documentos)
    embeddings = criar_embeddings(settings.modelo_embeddings)

    if manifesto_path.exists():
        try:
            manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
            if manifesto.get("digital") == digital and manifesto.get("chunks") == len(chunks):
                store = _abrir_store(settings, embeddings)
                if store._collection.count() == len(chunks):
                    log.info("Índice reaproveitado (%d trechos).", len(chunks))
                    return IndiceVetorial(store)
        except Exception as erro:  # índice corrompido: reconstrói
            log.warning("Índice existente inválido (%s); reconstruindo.", erro)

    log.info("Construindo índice vetorial (%d trechos)...", len(chunks))
    if settings.diretorio_indice.exists():
        shutil.rmtree(settings.diretorio_indice, ignore_errors=True)
    store = _abrir_store(settings, embeddings)
    total = len(chunks)
    for ini in range(0, total, lote):
        parte = chunks[ini : ini + lote]
        store.add_texts(
            texts=[c.texto for c in parte],
            metadatas=[c.meta for c in parte],
            ids=[c.id for c in parte],
        )
        if progresso:
            progresso(min(ini + lote, total), total)
    manifesto_path.write_text(
        json.dumps({"digital": digital, "chunks": total, "modelo": settings.modelo_embeddings}, indent=2),
        encoding="utf-8",
    )
    return IndiceVetorial(store)
