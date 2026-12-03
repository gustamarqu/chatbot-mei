"""Catálogo das fontes (PDFs) usadas pelo assistente.

Cada PDF tem um formato próprio de perguntas e respostas, então cada fonte aponta
para o seu parser. Os metadados aqui (órgão, referência, aviso) são mostrados ao
usuário e enviados ao modelo, para que a resposta sempre diga de onde veio a
informação e até quando ela vale.

Para incluir um PDF novo: copie-o para data/pdfs/, adicione uma entrada em
DOCUMENTOS e, se o formato for diferente, crie um parser em parsers.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Diretório padrão dos PDFs (raiz do projeto / data / pdfs)
PDF_DIR = Path(__file__).resolve().parent.parent / "data" / "pdfs"


@dataclass(frozen=True)
class Documento:
    id: str
    arquivo: str
    nome_curto: str          # aparece nas citações: "IRPF 2024"
    titulo: str
    orgao: str
    referencia: str          # versão/data do documento
    tipo: str                # "oficial" ou "compilacao"
    parser: str              # chave em parsers.PARSERS
    palavras_chave: tuple[str, ...]
    aviso: str = ""          # alerta de vigência, mostrado ao usuário e ao modelo

    @property
    def caminho(self) -> Path:
        return PDF_DIR / self.arquivo

    @property
    def rotulo_tipo(self) -> str:
        return "oficial" if self.tipo == "oficial" else "compilação adaptada (não é o texto oficial)"


DOCUMENTOS: tuple[Documento, ...] = (
    Documento(
        id="simei",
        arquivo="mei_simei_cgsn_2025-04-29.pdf",
        nome_curto="MEI e Simei (CGSN)",
        titulo="Perguntas e Respostas MEI e Simei",
        orgao="Secretaria-Executiva do Comitê Gestor do Simples Nacional (CGSN)",
        referencia="atualizado em 29/04/2025",
        tipo="oficial",
        parser="simei",
        palavras_chave=(
            "simei", "das", "dasmei", "dasn", "dasn-simei", "pgmei", "desenquadramento",
            "desenquadrar", "dte-sn", "parcelamento", "restituicao",
        ),
        aviso="Material de apoio do próprio CGSN: não dispensa a consulta à legislação.",
    ),
    Documento(
        id="portal_mei",
        arquivo="mei_portal_empreendedor_2026-02.pdf",
        nome_curto="Portal do Empreendedor (MEI)",
        titulo="Perguntas frequentes do Portal do Empreendedor (compilação)",
        orgao="Governo Federal - Portal do Empreendedor",
        referencia="compilado em fevereiro de 2026",
        tipo="compilacao",
        parser="portal_mei",
        palavras_chave=(
            "ccmei", "formalizacao", "formalizar", "abrir mei", "cadastur", "esocial",
            "bolsa familia", "seguro-desemprego", "nome social", "salao parceiro",
            "certificado", "alvara", "inscricao", "baixa",
        ),
        aviso=(
            "O próprio arquivo informa tratar-se de texto adaptado das perguntas frequentes do site; "
            "ele não substitui o Portal do Empreendedor nem a legislação."
        ),
    ),
    Documento(
        id="irpf_2024",
        arquivo="irpf_2024_perguntas_respostas.pdf",
        nome_curto="IRPF 2024",
        titulo="Imposto sobre a Renda - Pessoa Física: Perguntas e Respostas",
        orgao="Receita Federal do Brasil",
        referencia="exercício 2024, ano-calendário 2023 (versão 1.0, de 03/05/2024)",
        tipo="oficial",
        parser="irpf",
        palavras_chave=(
            "irpf", "imposto de renda", "declaracao de ajuste", "ajuste anual", "daa",
            "carne-leao", "carne leao", "dependente", "ganho de capital", "rendimentos isentos",
            "deducao", "deducoes", "restituicao", "malha fina", "bens e direitos",
        ),
        aviso=(
            "Vale para a declaração do exercício 2024 (ano-calendário 2023). Limites, tabelas e "
            "regras de anos posteriores podem ser diferentes."
        ),
    ),
    Documento(
        id="dirf_2025",
        arquivo="dirf_2025_perguntas_respostas.pdf",
        nome_curto="Dirf 2025",
        titulo="Declaração do Imposto sobre a Renda Retido na Fonte (Dirf 2025): Perguntas e Respostas",
        orgao="Receita Federal do Brasil",
        referencia="exercício 2025, ano-calendário 2024 (versão 1.0, de 30/12/2024)",
        tipo="oficial",
        parser="dirf",
        palavras_chave=(
            "dirf", "retido na fonte", "irrf", "fonte pagadora", "efd-reinf", "reinf",
            "comprovante de rendimentos", "beneficiario", "pgd dirf",
        ),
        aviso=(
            "Segundo o próprio documento, a Dirf foi substituída pela EFD-Reinf e pelo eSocial para "
            "fatos geradores a partir de 1º/01/2025; este material vale para o ano-calendário 2024."
        ),
    ),
)

POR_ID: dict[str, Documento] = {d.id: d for d in DOCUMENTOS}


def ids_validos() -> list[str]:
    return [d.id for d in DOCUMENTOS]
