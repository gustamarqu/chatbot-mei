"""Busca lexical (BM25) em Python puro.

Complementa a busca vetorial: embeddings entendem sinônimos, mas o BM25 acerta
siglas e termos exatos (DASN-Simei, Dirf, carnê-leão, "0561", "R$ 81.000").
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter, defaultdict
from typing import Iterable, Optional, Sequence


def sem_acentos(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


# Atenção: "das" NÃO é stopword aqui, porque DAS é a sigla do documento de arrecadação do MEI.
_STOP = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "do", "da", "dos", "em", "no",
    "na", "nos", "nas", "por", "para", "pra", "com", "sem", "sob", "sobre", "entre", "e", "ou",
    "mas", "que", "se", "ao", "aos", "à", "às", "pelo", "pela", "pelos", "pelas", "este", "esta",
    "esse", "essa", "isso", "isto", "eu", "voce", "voces", "ele", "ela", "eles", "elas", "meu",
    "minha", "seu", "sua", "ser", "estar", "ter", "haver", "foi", "sao", "era", "é", "tem", "há",
    "como", "qual", "quais", "quando", "onde", "quem", "quanto", "quanta", "porque", "pode",
    "podem", "poder", "deve", "devem", "dever", "mais", "menos", "muito", "ja", "ainda", "tambem",
    "so", "apenas", "ate", "vai", "vou", "fazer", "posso", "preciso", "caso", "sera", "sendo",
}
_STOP = {sem_acentos(w) for w in _STOP}

_SUFIXOS = (("coes", "cao"), ("soes", "sao"), ("oes", "ao"), ("aes", "ao"), ("ais", "al"),
            ("eis", "el"), ("ns", "m"), ("res", "r"), ("s", ""))


def _radical(w: str) -> str:
    """Normalização de plural bem simples (o mesmo para consulta e documentos)."""
    if len(w) <= 3 or w.isdigit():
        return w
    for suf, rep in _SUFIXOS:
        if w.endswith(suf) and len(w) - len(suf) + len(rep) >= 3:
            return w[: len(w) - len(suf)] + rep
    return w


def tokenizar(texto: str) -> list[str]:
    t = sem_acentos(texto.lower())
    t = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", t)       # 81.000 -> 81000
    tokens = re.findall(r"[a-z0-9]+", t)
    return [_radical(w) for w in tokens if w not in _STOP and len(w) > 1]


class BM25:
    def __init__(self, documentos: Sequence[Iterable[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf: list[Counter] = [Counter(d) for d in documentos]
        self.n = len(self.tf)
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = (sum(self.len) / self.n) if self.n else 0.0
        self.invertido: dict[str, list[int]] = defaultdict(list)
        for i, c in enumerate(self.tf):
            for termo in c:
                self.invertido[termo].append(i)

    def _idf(self, termo: str) -> float:
        df = len(self.invertido.get(termo, ()))
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5))

    def buscar(self, consulta: Sequence[str], k: int = 10, permitidos: Optional[set[int]] = None) -> list[tuple[int, float]]:
        """Retorna [(índice_do_documento, score)] ordenado, só com score > 0."""
        scores: dict[int, float] = defaultdict(float)
        for termo in set(consulta):
            idf = self._idf(termo)
            for i in self.invertido.get(termo, ()):
                if permitidos is not None and i not in permitidos:
                    continue
                f = self.tf[i][termo]
                denom = f + self.k1 * (1 - self.b + self.b * self.len[i] / (self.avg or 1))
                scores[i] += idf * f * (self.k1 + 1) / denom
        return sorted(scores.items(), key=lambda x: -x[1])[:k]
