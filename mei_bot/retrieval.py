"""Recuperação híbrida de trechos.

1. BM25 (termos exatos, siglas, números) e busca vetorial (significado) rodam
   separadamente e são fundidas por Reciprocal Rank Fusion (RRF).
2. Se a pergunta cita um documento ("Dirf", "imposto de renda", "DASN"), os
   trechos desse documento ganham um reforço leve (não é um filtro).
3. Respostas costumam dizer "consulte a pergunta 335": esses trechos
   referenciados entram como contexto extra.

Este módulo não depende de LangChain/Chroma: a busca vetorial é injetada
(`vector_search`), o que permite testar toda a lógica sem baixar modelos.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Collection, Optional, Sequence

from .catalog import DOCUMENTOS
from .chunking import Chunk
from .lexical import BM25, sem_acentos, tokenizar

# (consulta, k, doc_ids permitidos ou None) -> [(chunk_id, similaridade 0..1)]
VectorSearch = Callable[[str, int, Optional[Collection[str]]], list[tuple[str, float]]]


@dataclass
class Hit:
    chunk: Chunk
    score: float
    sim: Optional[float] = None       # similaridade vetorial (cosseno), se disponível
    origem: str = "busca"             # "busca" ou "referência"


def _norm_consulta(texto: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", sem_acentos(texto.lower())) + " "


def documentos_citados(consulta: str) -> set[str]:
    """Documentos cujas palavras-chave aparecem na consulta."""
    q = _norm_consulta(consulta)
    achados = set()
    for doc in DOCUMENTOS:
        for kw in doc.palavras_chave:
            if _norm_consulta(kw) in q:
                achados.add(doc.id)
                break
    if re.search(r"\bmei\b|microempreendedor", q):
        achados.update({"simei", "portal_mei"})
    return achados


# "pergunta 335", "perguntas 177 e 229", "Pergunta 6.6", "perguntas 3.1, 3.2 e 3.4"
_REF = re.compile(r"[Pp]erguntas?\s+((?:\d{1,3}(?:\.\d{1,2})?)(?:\s*(?:,|e|ou)\s*\d{1,3}(?:\.\d{1,2})?)*)")
_NUM = re.compile(r"\d{1,3}(?:\.\d{1,2})?")


def referencias(chunk: Chunk) -> list[tuple[str, str]]:
    """Chaves (doc_id, numero) citadas no texto da resposta, no mesmo documento."""
    doc_id = chunk.doc_id
    chaves: list[tuple[str, str]] = []
    resposta = chunk.texto.split("\nResposta", 1)[-1]
    for bloco in _REF.finditer(resposta):
        for n in _NUM.findall(bloco.group(1)):
            if doc_id == "irpf_2024" and "." not in n:
                n = f"{int(n):03d}"
            elif doc_id in ("simei", "dirf_2025") and "." not in n:
                continue                      # esses documentos só numeram como "N.N"
            chave = (doc_id, n)
            if chave != chunk.qa_key and chave not in chaves:
                chaves.append(chave)
    return chaves


class HybridRetriever:
    def __init__(
        self,
        chunks: Sequence[Chunk],
        vector_search: Optional[VectorSearch] = None,
        *,
        k: int = 8,
        k_candidatos: int = 30,
        rrf_k: int = 60,
        peso_vetorial: float = 1.0,
        peso_lexical: float = 1.0,
        reforco_documento: float = 1.25,
        max_partes_por_pergunta: int = 2,
        max_referencias: int = 2,
        sim_minima: float = 0.0,
    ):
        self.chunks = list(chunks)
        self.por_id = {c.id: i for i, c in enumerate(self.chunks)}
        self.vector_search = vector_search
        self.k, self.k_candidatos, self.rrf_k = k, k_candidatos, rrf_k
        self.peso_vetorial, self.peso_lexical = peso_vetorial, peso_lexical
        self.reforco_documento = reforco_documento
        self.max_partes = max_partes_por_pergunta
        self.max_referencias = max_referencias
        self.sim_minima = sim_minima
        self.bm25 = BM25([tokenizar(c.texto_lexical) for c in self.chunks])
        self.primeiro_por_chave: dict[tuple[str, str], Chunk] = {}
        for c in self.chunks:
            self.primeiro_por_chave.setdefault(c.qa_key, c)

    # ------------------------------------------------------------------
    def retrieve(self, consulta: str, doc_ids: Optional[Collection[str]] = None, k: Optional[int] = None) -> list[Hit]:
        k = k or self.k
        permitidos = None
        if doc_ids is not None:
            permitidos = {i for i, c in enumerate(self.chunks) if c.doc_id in doc_ids}

        # --- lexical
        lexical = self.bm25.buscar(tokenizar(consulta), self.k_candidatos, permitidos)
        scores: dict[int, float] = {}
        for rank, (i, _) in enumerate(lexical, start=1):
            scores[i] = scores.get(i, 0.0) + self.peso_lexical / (self.rrf_k + rank)

        # --- vetorial
        sims: dict[int, float] = {}
        if self.vector_search is not None:
            for rank, (cid, sim) in enumerate(self.vector_search(consulta, self.k_candidatos, doc_ids), start=1):
                i = self.por_id.get(cid)
                if i is None:
                    continue
                sims[i] = sim
                scores[i] = scores.get(i, 0.0) + self.peso_vetorial / (self.rrf_k + rank)

        if not scores:
            return []

        # --- reforço por documento citado
        citados = documentos_citados(consulta)
        if citados and self.reforco_documento != 1.0:
            for i in scores:
                if self.chunks[i].doc_id in citados:
                    scores[i] *= self.reforco_documento

        # --- seleção (limita partes repetidas da mesma pergunta)
        ordenados = sorted(scores.items(), key=lambda x: -x[1])
        hits: list[Hit] = []
        por_pergunta: dict[tuple[str, str], int] = {}
        for i, sc in ordenados:
            c = self.chunks[i]
            if por_pergunta.get(c.qa_key, 0) >= self.max_partes:
                continue
            por_pergunta[c.qa_key] = por_pergunta.get(c.qa_key, 0) + 1
            hits.append(Hit(c, sc, sims.get(i)))
            if len(hits) >= k:
                break

        # --- corte por similaridade mínima (desligado por padrão: 0.0)
        if self.sim_minima and hits and self.vector_search is not None:
            melhor = max((h.sim for h in hits if h.sim is not None), default=None)
            if melhor is not None and melhor < self.sim_minima and not self._tem_lexical_forte(lexical):
                return []

        return hits + self._expandir_referencias(hits, permitidos)

    # ------------------------------------------------------------------
    @staticmethod
    def _tem_lexical_forte(lexical: list[tuple[int, float]]) -> bool:
        return bool(lexical) and lexical[0][1] >= 8.0

    def _expandir_referencias(self, hits: list[Hit], permitidos: Optional[set[int]]) -> list[Hit]:
        presentes = {h.chunk.qa_key for h in hits}
        extras: list[Hit] = []
        for h in hits[:3]:
            for chave in referencias(h.chunk):
                if len(extras) >= self.max_referencias:
                    return extras
                alvo = self.primeiro_por_chave.get(chave)
                if alvo is None or chave in presentes:
                    continue
                if permitidos is not None and self.por_id[alvo.id] not in permitidos:
                    continue
                presentes.add(chave)
                extras.append(Hit(alvo, 0.0, None, origem="referência"))
        return extras
