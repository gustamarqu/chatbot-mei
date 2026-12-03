"""Parsers: transformam cada PDF em uma lista de perguntas e respostas (QA).

Os quatro PDFs têm o mesmo espírito (perguntas numeradas seguidas de respostas),
mas formatos diferentes. Um motor comum (`_extrair`) percorre as linhas e cada
formato só informa como reconhecer o início de uma pergunta e um título de seção.

Decisões importantes:
- A numeração é validada em sequência. Isso evita confundir itens de lista
  ("1. Acesse o site...") com o início de uma nova pergunta.
- Perguntas que quebram em várias linhas são remontadas até o "?".
- Blocos repetidos pelo próprio PDF (ex.: perguntas 74 a 78 do Portal) são
  descartados.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .catalog import Documento
from .pdf_text import (
    Line,
    find_first_page,
    join_question,
    read_pages,
    reflow,
    sentence_case,
    to_lines,
)

log = logging.getLogger(__name__)

# Aumente quando mudar qualquer regra de parsing: força a reindexação.
PARSER_VERSION = "1.1"


@dataclass
class QA:
    doc_id: str
    numero: str
    pergunta: str
    resposta: str
    secao: str = ""
    pagina: int = 0


# ---------------------------------------------------------------------------
# Motor comum
# ---------------------------------------------------------------------------
class _Spec:
    """Regras específicas de um formato de PDF."""

    exigir_interrogacao = False   # só aceita "início de pergunta" se houver "?"
    max_linhas_pergunta = 6

    def candidato(self, texto: str) -> Optional[tuple[str, str]]:
        """(token_do_numero, resto_da_linha) se a linha parece início de pergunta."""
        raise NotImplementedError

    def resolver(self, token: str, primeira_linha: str) -> Optional[tuple[str, str]]:
        """(numero_canonico, tipo) com tipo 'novo' ou 'duplicada'; None se não for pergunta."""
        raise NotImplementedError

    def confirmar(self, numero: str, primeira_linha: str, tipo: str) -> None:
        """Atualiza o estado depois que a pergunta foi aceita."""

    def eh_titulo(self, texto: str) -> bool:
        return False

    def rotulo_secao(self, titulos: list[str]) -> str:
        return _juntar_titulos([sentence_case(t) for t in titulos])


@dataclass
class _Inicio:
    idx: int
    numero: str
    pergunta: str
    fim_pergunta: int
    pagina: int
    duplicada: bool
    titulos: list[str]
    inicio_bloco: int      # índice onde começam os títulos que antecedem a pergunta


def _coletar_pergunta(textos: list[str], i: int, primeira: str, spec: _Spec) -> tuple[str, int, bool]:
    """Remonta a pergunta (que pode ocupar até N linhas). Retorna (texto, próxima_linha, achou_?)."""
    partes = [primeira]
    if primeira.rstrip().endswith("?"):
        return join_question(partes), i + 1, True
    j, extras = i + 1, 0
    while j < len(textos) and extras < spec.max_linhas_pergunta - 1:
        t = textos[j].strip()
        j += 1
        if not t:
            continue
        partes.append(t)
        extras += 1
        if t.endswith("?"):
            return join_question(partes), j, True
    # Sem "?": algumas perguntas da fonte são frases afirmativas. Usa até o fim da 1ª frase.
    acumulado = [primeira]
    k = i + 1
    while not acumulado[-1].rstrip().endswith(".") and k < min(len(textos), i + spec.max_linhas_pergunta):
        if textos[k].strip():
            acumulado.append(textos[k].strip())
        k += 1
    if acumulado[-1].rstrip().endswith("."):
        return join_question(acumulado), k, False
    return join_question([primeira]), i + 1, "?" in primeira


def _extrair(lines: list[Line], spec: _Spec) -> list[tuple[_Inicio, list[str]]]:
    textos = [l.text for l in lines]
    inicios: list[_Inicio] = []
    i = 0
    limite_titulos = 0   # não "roubar" títulos de dentro da pergunta anterior
    while i < len(textos):
        cand = spec.candidato(textos[i])
        if cand:
            token, resto = cand
            res = spec.resolver(token, resto)
            if res:
                numero, tipo = res
                pergunta, prox, achou = _coletar_pergunta(textos, i, resto, spec)
                if spec.exigir_interrogacao and not achou and tipo == "novo":
                    i += 1
                    continue
                # títulos imediatamente anteriores (linhas em branco são ignoradas)
                titulos: list[str] = []
                inicio_bloco = i
                j = i - 1
                while j >= limite_titulos and len(titulos) < 5:
                    if textos[j] == "":
                        j -= 1
                        continue
                    if spec.eh_titulo(textos[j]):
                        titulos.insert(0, textos[j])
                        inicio_bloco = j
                        j -= 1
                        continue
                    break
                spec.confirmar(numero, resto, tipo)
                inicios.append(
                    _Inicio(i, numero, pergunta, prox, lines[i].page, tipo == "duplicada", titulos, inicio_bloco)
                )
                limite_titulos = prox
                i = prox
                continue
        i += 1

    itens: list[tuple[_Inicio, list[str]]] = []
    for k, ini in enumerate(inicios):
        fim = inicios[k + 1].inicio_bloco if k + 1 < len(inicios) else len(textos)
        itens.append((ini, textos[ini.fim_pergunta:fim]))
    return itens


def _montar(
    doc_id: str,
    itens: list[tuple[_Inicio, list[str]]],
    spec: _Spec,
    secao_por_numero: Optional[Callable[[str], str]] = None,
) -> list[QA]:
    qas: list[QA] = []
    vistos: set[str] = set()
    secao_atual = ""
    for ini, resp_linhas in itens:
        if ini.titulos:
            secao_atual = spec.rotulo_secao(ini.titulos)
        if ini.duplicada:
            continue
        if ini.numero in vistos:
            log.warning("%s: número repetido %s ignorado", doc_id, ini.numero)
            continue
        vistos.add(ini.numero)
        secao = secao_por_numero(ini.numero) if secao_por_numero else secao_atual
        qas.append(
            QA(
                doc_id=doc_id,
                numero=ini.numero,
                pergunta=ini.pergunta,
                resposta=reflow(resp_linhas),
                secao=secao or secao_atual,
                pagina=ini.pagina,
            )
        )
    return qas


def _juntar_titulos(titulos: list[str]) -> str:
    """Une títulos de seção; se um termina em travessão, a linha seguinte é continuação."""
    out = ""
    for t in titulos:
        if not out:
            out = t
        elif out.endswith(("–", "-", "—")):
            out += " " + t
        else:
            out += " – " + t
    return out


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\W+", " ", s.lower()).strip()


# ---------------------------------------------------------------------------
# IRPF: "001 — Pergunta?"
# ---------------------------------------------------------------------------
class _IrpfSpec(_Spec):
    """Perguntas de 3 dígitos ("194 — ..."). Na fonte há variações: hífen em vez
    de travessão, ausência de espaço e até um erro de digitação ("0820 —")."""

    _rx = re.compile(r"^\s*(\d{3,4})\s*[—–-]\s*(\S.*)$")

    def __init__(self) -> None:
        self.ultimo = 0

    def candidato(self, texto: str):
        m = self._rx.match(texto)
        return (m.group(1), m.group(2)) if m else None

    def resolver(self, token: str, primeira_linha: str):
        candidatos = [int(token)]
        if len(token) == 4:
            candidatos.append(int(token[:3]))
        for n in candidatos:
            if self.ultimo < n <= self.ultimo + 5:
                if n != self.ultimo + 1:
                    log.warning("IRPF: salto de numeração %s -> %s", self.ultimo, n)
                return f"{n:03d}", "novo"
        return None

    def confirmar(self, numero: str, primeira_linha: str, tipo: str) -> None:
        self.ultimo = int(numero)

    def eh_titulo(self, texto: str) -> bool:
        t = texto.strip()
        if not (4 <= len(t) <= 140) or t != t.upper():
            return False
        if not re.search(r"[A-ZÀ-Ú]{3}", t) or re.search(r"\d{3}\s*[—–-]", t):
            return False
        return not t.startswith("(")


# ---------------------------------------------------------------------------
# Portal do Empreendedor: "12. Pergunta?" + títulos "🔹 Assunto"
# ---------------------------------------------------------------------------
class _PortalSpec(_Spec):
    exigir_interrogacao = True
    max_linhas_pergunta = 10   # há perguntas longas, com "contextualização"
    _rx = re.compile(r"^\s*(\d{1,3})\.\s+(\S.*)$")

    def __init__(self) -> None:
        self.ultimo = 0
        self.primeira_linha: dict[int, str] = {}

    def candidato(self, texto: str):
        m = self._rx.match(texto)
        return (m.group(1), m.group(2)) if m else None

    def resolver(self, token: str, primeira_linha: str):
        n = int(token)
        if n == self.ultimo + 1:
            return str(n), "novo"
        # o PDF repete um bloco inteiro (74 a 78): só aceita se for a MESMA pergunta
        if n in self.primeira_linha and self.primeira_linha[n] == _norm(primeira_linha):
            return str(n), "duplicada"
        return None

    def confirmar(self, numero: str, primeira_linha: str, tipo: str) -> None:
        if tipo == "novo":
            self.ultimo = int(numero)
            self.primeira_linha[int(numero)] = _norm(primeira_linha)

    def eh_titulo(self, texto: str) -> bool:
        return texto.startswith("🔹")

    def rotulo_secao(self, titulos: list[str]) -> str:
        return " – ".join(t.lstrip("🔹").strip() for t in titulos)


# ---------------------------------------------------------------------------
# Simei (CGSN): "1.2. Pergunta?" com capítulos "1. Título"
# ---------------------------------------------------------------------------
class _SimeiSpec(_Spec):
    _rx = re.compile(r"^\s*(\d{1,2}\.\d{1,2})\.\s+(\S.*)$")
    _rx_cap = re.compile(r"^\d{1,2}\.\s+\S")

    def __init__(self) -> None:
        self.vistos: set[str] = set()

    def candidato(self, texto: str):
        if "...." in texto:
            return None
        m = self._rx.match(texto)
        return (m.group(1), m.group(2)) if m else None

    def resolver(self, token: str, primeira_linha: str):
        return (token, "novo") if token not in self.vistos else None

    def confirmar(self, numero: str, primeira_linha: str, tipo: str) -> None:
        self.vistos.add(numero)

    def eh_titulo(self, texto: str) -> bool:
        t = texto.strip()
        return bool(self._rx_cap.match(t)) and len(t) < 110 and not t.endswith((".", "?", ":", ";", ")"))


# ---------------------------------------------------------------------------
# Dirf: "1.1 Pergunta?" com seções "1 INFORMAÇÕES GERAIS"
# ---------------------------------------------------------------------------
class _DirfSpec(_Spec):
    _rx = re.compile(r"^\s*(\d{1,2}\.\d{1,2})\s+(\S.*)$")
    _rx_sec = re.compile(r"^\d{1,2}\s+[A-ZÀ-Ú][A-ZÀ-Ú\s\-–/,]+$")

    def __init__(self) -> None:
        self.vistos: set[str] = set()

    def candidato(self, texto: str):
        if "...." in texto:
            return None
        m = self._rx.match(texto)
        return (m.group(1), m.group(2)) if m else None

    def resolver(self, token: str, primeira_linha: str):
        return (token, "novo") if token not in self.vistos else None

    def confirmar(self, numero: str, primeira_linha: str, tipo: str) -> None:
        self.vistos.add(numero)

    def eh_titulo(self, texto: str) -> bool:
        return bool(self._rx_sec.match(texto.strip()))

    def rotulo_secao(self, titulos: list[str]) -> str:
        return _juntar_titulos([sentence_case(re.sub(r"^\d{1,2}\s+", "", t)) for t in titulos])


# ---------------------------------------------------------------------------
# Funções públicas por documento
# ---------------------------------------------------------------------------
def parse_irpf(path: Path, doc_id: str) -> list[QA]:
    pages = read_pages(path)
    inicio = find_first_page(pages, r"^\s*001\s*[—–-]\s*\S")
    lines = to_lines(pages, first_page=inicio, noise=(r"^Retorno ao sumário",), strip_page_number=True)
    spec = _IrpfSpec()
    return _montar(doc_id, _extrair(lines, spec), spec)


def parse_portal_mei(path: Path, doc_id: str) -> list[QA]:
    pages = read_pages(path)
    inicio = find_first_page(pages, r"^🔹")
    lines = to_lines(pages, first_page=inicio)
    spec = _PortalSpec()
    return _montar(doc_id, _extrair(lines, spec), spec)


def _capitulos_simei(pages: list[str]) -> dict[str, str]:
    """Lê o sumário (páginas 2-3) para obter o nome de cada capítulo."""
    caps: dict[str, str] = {}
    rx = re.compile(r"^(\d{1,2})\.\s+(\D.*?)\s*\.{4,}")
    for raw in pages[1:3]:
        for ln in raw.split("\n"):
            m = rx.match(ln.strip())
            if m:
                caps[m.group(1)] = m.group(2).strip()
    return caps


def parse_simei(path: Path, doc_id: str) -> list[QA]:
    pages = read_pages(path)
    inicio = find_first_page(pages, r"^\s*1\.1\.\s+Em que consiste\?\s*$")
    caps = _capitulos_simei(pages)
    lines = to_lines(
        pages,
        first_page=inicio,
        noise=(r"^Voltar ao Sumário",),
        strip_page_number=True,
    )
    spec = _SimeiSpec()
    return _montar(
        doc_id,
        _extrair(lines, spec),
        spec,
        secao_por_numero=lambda n: caps.get(n.split(".")[0], ""),
    )


def parse_dirf(path: Path, doc_id: str) -> list[QA]:
    pages = read_pages(path)
    inicio = find_first_page(pages, r"^\s*1\.1\s+O que é a Dirf\?\s*$")
    lines = to_lines(pages, first_page=inicio)
    spec = _DirfSpec()
    return _montar(doc_id, _extrair(lines, spec), spec)


PARSERS: dict[str, Callable[[Path, str], list[QA]]] = {
    "irpf": parse_irpf,
    "portal_mei": parse_portal_mei,
    "simei": parse_simei,
    "dirf": parse_dirf,
}


def parse_documento(doc: Documento) -> list[QA]:
    if doc.parser not in PARSERS:
        raise KeyError(f"Parser desconhecido: {doc.parser}")
    if not doc.caminho.exists():
        raise FileNotFoundError(f"PDF não encontrado: {doc.caminho}")
    return PARSERS[doc.parser](doc.caminho, doc.id)


def relatorio(qas: list[QA]) -> dict:
    """Resumo de qualidade do parsing (usado nos testes e em scripts/build_index.py)."""
    sem_resposta = [q.numero for q in qas if len(q.resposta) < 20]
    sem_interrogacao = [q.numero for q in qas if "?" not in q.pergunta]
    tamanhos = sorted(len(q.resposta) for q in qas) or [0]
    return {
        "perguntas": len(qas),
        "respostas_vazias_ou_curtas": sem_resposta,
        "perguntas_sem_interrogacao": sem_interrogacao,
        "resposta_min": tamanhos[0],
        "resposta_mediana": tamanhos[len(tamanhos) // 2],
        "resposta_max": tamanhos[-1],
    }
