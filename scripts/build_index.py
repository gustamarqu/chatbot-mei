"""Lê os PDFs, valida o parsing e (opcionalmente) constrói o índice vetorial.

Uso:
  python scripts/build_index.py --report          # só valida o parsing (rápido, sem modelos)
  python scripts/build_index.py                   # parsing + índice vetorial
  python scripts/build_index.py --rebuild         # apaga o índice e refaz
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mei_bot.catalog import DOCUMENTOS
from mei_bot.parsers import parse_documento, relatorio


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", action="store_true", help="apenas relatório do parsing")
    ap.add_argument("--rebuild", action="store_true", help="apaga e reconstrói o índice vetorial")
    args = ap.parse_args()

    total = 0
    for doc in DOCUMENTOS:
        qas = parse_documento(doc)
        r = relatorio(qas)
        total += r["perguntas"]
        print(f"{doc.id:<11} {r['perguntas']:>4} perguntas | resposta mediana {r['resposta_mediana']} car. | máx {r['resposta_max']}")
        if r["respostas_vazias_ou_curtas"]:
            print("   atenção, respostas curtas:", r["respostas_vazias_ou_curtas"])
        if r["perguntas_sem_interrogacao"]:
            print("   perguntas sem '?':", r["perguntas_sem_interrogacao"])
    print(f"Total: {total} perguntas")
    if args.report:
        return 0

    from mei_bot.pipeline import carregar_chunks, Settings
    from mei_bot.index import carregar_ou_construir
    from mei_bot.settings import carregar_ambiente

    carregar_ambiente()
    settings = Settings.do_ambiente()
    if args.rebuild:
        shutil.rmtree(settings.diretorio_indice, ignore_errors=True)
    chunks = carregar_chunks()
    print(f"{len(chunks)} trechos. Gerando embeddings com {settings.modelo_embeddings} (1ª vez baixa o modelo)...")
    carregar_ou_construir(settings, DOCUMENTOS, chunks, lambda a, b: print(f"  {a}/{b}", end="\r"))
    print("\nÍndice pronto em", settings.diretorio_indice)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
