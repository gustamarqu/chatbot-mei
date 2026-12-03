"""Chunking orientado à estrutura: cada pergunta + resposta vira um trecho.

Respostas muito longas são divididas em partes, e TODAS as partes carregam a
pergunta e o tema no começo. Assim cada trecho é compreensível sozinho e a
busca encontra a parte certa de uma resposta longa.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .catalog import POR_ID
from .parsers import QA

MAX_CHARS = 1500       # tamanho máximo da parte da resposta (sem o cabeçalho)
OVERLAP_CHARS = 150    # sobreposição entre partes consecutivas


@dataclass
class Chunk:
    id: str
    texto: str                       # o que é embutido (embeddings) e mostrado ao modelo
    meta: dict = field(default_factory=dict)

    @property
    def doc_id(self) -> str:
        return self.meta["doc_id"]

    @property
    def qa_key(self) -> tuple[str, str]:
        return (self.meta["doc_id"], self.meta["numero"])

    @property
    def texto_lexical(self) -> str:
        """Texto para BM25: a pergunta e o tema pesam mais (aparecem 2x)."""
        m = self.meta
        return f"{m['pergunta']} {m['pergunta']} {m['secao']} {self.texto}"


def dividir_texto(texto: str, max_chars: int = MAX_CHARS, overlap: int = OVERLAP_CHARS) -> list[str]:
    """Divide em partes de até `max_chars`, respeitando quebras de linha/frases."""
    texto = texto.strip()
    if len(texto) <= max_chars:
        return [texto]

    # 1) quebra linhas gigantes em frases
    unidades: list[str] = []
    for linha in texto.split("\n"):
        if len(linha) <= max_chars:
            unidades.append(linha)
            continue
        atual = ""
        for frase in re.split(r"(?<=[.;:])\s+", linha):
            while len(frase) > max_chars:             # frase patológica: corte duro
                unidades.append(frase[:max_chars])
                frase = frase[max_chars:]
            if atual and len(atual) + 1 + len(frase) > max_chars:
                unidades.append(atual)
                atual = frase
            else:
                atual = f"{atual} {frase}".strip()
        if atual:
            unidades.append(atual)

    # 2) agrupa unidades até o limite, com sobreposição de linhas finais
    partes: list[str] = []
    grupo: list[str] = []
    tamanho = 0
    for u in unidades:
        if grupo and tamanho + 1 + len(u) > max_chars:
            partes.append("\n".join(grupo).strip())
            sobra: list[str] = []
            soma = 0
            for g in reversed(grupo):
                if soma + len(g) > overlap:
                    break
                sobra.insert(0, g)
                soma += len(g) + 1
            grupo, tamanho = sobra, soma
        grupo.append(u)
        tamanho += len(u) + 1
    if grupo:
        partes.append("\n".join(grupo).strip())
    return [p for p in partes if p]


def montar_chunks(qas: list[QA], max_chars: int = MAX_CHARS, overlap: int = OVERLAP_CHARS) -> list[Chunk]:
    chunks: list[Chunk] = []
    for qa in qas:
        doc = POR_ID[qa.doc_id]
        partes = dividir_texto(qa.resposta, max_chars, overlap) if qa.resposta else [""]
        for i, parte in enumerate(partes, start=1):
            linhas = [f"Fonte: {doc.nome_curto}"]
            if qa.secao:
                linhas.append(f"Tema: {qa.secao}")
            linhas.append(f"Pergunta: {qa.pergunta}")
            linhas.append(f"Resposta{' (parte %d de %d)' % (i, len(partes)) if len(partes) > 1 else ''}: {parte}")
            chunks.append(
                Chunk(
                    id=f"{qa.doc_id}:{qa.numero}:{i}",
                    texto="\n".join(linhas),
                    meta={
                        "chunk_id": f"{qa.doc_id}:{qa.numero}:{i}",
                        "doc_id": qa.doc_id,
                        "numero": qa.numero,
                        "pergunta": qa.pergunta,
                        "secao": qa.secao,
                        "pagina": qa.pagina,
                        "parte": i,
                        "partes": len(partes),
                    },
                )
            )
    return chunks
