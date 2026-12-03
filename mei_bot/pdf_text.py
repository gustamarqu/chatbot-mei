"""Leitura e limpeza de texto dos PDFs.

O pypdf entrega o texto com alguns artefatos (espaços sobrando, "ano -calendário",
quebras de linha no meio de frases, número da página no topo). Aqui eles são
corrigidos de forma conservadora, sem mexer no conteúdo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from pypdf import PdfReader


@dataclass(frozen=True)
class Line:
    """Uma linha de texto e a página (1-based) de onde veio."""

    page: int
    text: str


# ---------------------------------------------------------------------------
# Limpeza de cada linha
# ---------------------------------------------------------------------------
_INLINE_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\u00a0\u2007\u202f]"), " "),            # espaços "especiais"
    (re.compile(r"\u00ad"), ""),                            # hífen opcional
    (re.compile(r"[ \t]+"), " "),                           # espaços repetidos
    (re.compile(r"(?<=\w) -(?=[A-Za-zÀ-ÿ])"), "-"),         # "ano -calendário" -> "ano-calendário"
    (re.compile(r" +([,.;:)])(?= |$)"), r"\1"),             # "texto ," -> "texto,"
    (re.compile(r"\bn ([º°])"), r"n\1"),                    # "n º" -> "nº"
)


def clean_inline(line: str) -> str:
    for rx, repl in _INLINE_FIXES:
        line = rx.sub(repl, line)
    return line.strip()


def read_pages(path: str | Path) -> list[str]:
    """Texto bruto de cada página (lista de strings, uma por página)."""
    reader = PdfReader(str(path))
    return [(page.extract_text() or "") for page in reader.pages]


def to_lines(
    pages: Sequence[str],
    *,
    first_page: int = 1,
    noise: Iterable[str] = (),
    strip_page_number: bool = False,
) -> list[Line]:
    """Converte páginas em linhas limpas.

    - first_page: ignora páginas anteriores (capa, sumário).
    - noise: expressões regulares de linhas a descartar (cabeçalhos/rodapés).
    - strip_page_number: descarta o número da página quando é a 1ª linha da página.
    """
    noise_rx = [re.compile(p) for p in noise]
    out: list[Line] = []
    for number, raw in enumerate(pages, start=1):
        if number < first_page:
            continue
        lines = [clean_inline(x) for x in raw.replace("\f", "\n").split("\n")]
        if strip_page_number:
            for i, text in enumerate(lines):
                if text:
                    if re.fullmatch(r"\d{1,3}", text):
                        lines[i] = ""
                    break
        for text in lines:
            if text and any(rx.search(text) for rx in noise_rx):
                continue
            out.append(Line(number, text))
    return out


def find_first_page(pages: Sequence[str], pattern: str) -> int:
    """Primeira página (1-based) com alguma linha que case com `pattern`."""
    rx = re.compile(pattern, re.MULTILINE)
    for number, raw in enumerate(pages, start=1):
        cleaned = "\n".join(clean_inline(x) for x in raw.split("\n"))
        if rx.search(cleaned):
            return number
    raise ValueError(f"Nenhuma página casa com o padrão: {pattern!r}")


# ---------------------------------------------------------------------------
# Reflow: junta linhas quebradas no meio da frase
# ---------------------------------------------------------------------------
_BULLET = re.compile(
    r"^(?:[•●▪◦*\-–—]\s|\d{1,2}\s*[-–—.)]\s|\(?[a-zA-Z]\)\s|[IVXL]+\s*[-–—]\s)"
)
_TERMINAL = (".", ":", ";", "?", "!")


def reflow(lines: Sequence[str]) -> str:
    """Remonta parágrafos: só junta uma linha à anterior quando a anterior não
    terminou a frase e a atual começa em minúscula (continuação evidente)."""
    out: list[str] = []
    for raw in lines:
        s = raw.strip()
        if not s:
            if out and out[-1] != "":
                out.append("")
            continue
        if out and out[-1] and not out[-1].endswith(_TERMINAL) and not _BULLET.match(s):
            first = s[0]
            if first.islower() or first in "(“\"":
                prev = out[-1]
                if prev.endswith("-") and first.islower():
                    out[-1] = prev + s            # "seguro-" + "desemprego"
                else:
                    out[-1] = prev + " " + s
                continue
        out.append(s)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out).strip()


def join_question(parts: Sequence[str]) -> str:
    """Junta as linhas de uma pergunta que quebrou em várias linhas."""
    text = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if not text:
            text = part
        elif text.endswith("-") and part[:1].islower():
            text += part
        else:
            text += " " + part
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------------
# Títulos em CAIXA ALTA -> caixa de frase (preservando siglas conhecidas)
# ---------------------------------------------------------------------------
_SIGLAS = {
    "CPF", "CNPJ", "IRPF", "IRRF", "IRPJ", "DAA", "MEI", "DAS", "ITR", "IOF", "INSS", "FGTS",
    "PGBL", "VGBL", "CSLL", "PIS", "COFINS", "ISS", "ICMS", "ONG", "RFB", "PJ", "PF", "LCA",
    "CRI", "CDB", "FII", "ETF", "IPCA", "CLT", "DARF", "GCAP", "SIMEI", "DASN", "CCMEI",
    "PGMEI", "ME", "EPP", "FAPI", "PSS", "DIRF", "CNAE", "CBO", "PDV", "ADT", "NIF", "ANS",
    "CNH", "IPTU", "IPVA", "DIRPF", "DIMOB", "RPPS", "SIAFI", "LGPD", "ESOCIAL", "RRA",
}


def sentence_case(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if not text or text != text.upper():
        return text
    words = []
    for w in text.lower().split(" "):
        core = re.sub(r"[^\wÀ-ÿ]", "", w).upper()
        words.append(w.upper() if core in _SIGLAS else w)
    result = " ".join(words)
    return result[:1].upper() + result[1:]
