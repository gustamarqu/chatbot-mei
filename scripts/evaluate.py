"""Mede a qualidade da recuperação com tests/golden_questions.json (hit@k).

Uso:
  python scripts/evaluate.py --lexical     # só BM25 (sem modelos, rápido)
  python scripts/evaluate.py               # híbrido (BM25 + vetorial)
  python scripts/evaluate.py -k 4 -v       # outro k e lista os erros

Rode depois de mudar chunking, modelo de embeddings ou pesos da busca.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mei_bot.pipeline import carregar_motor

GOLDEN = Path(__file__).resolve().parent.parent / "tests" / "golden_questions.json"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-k", type=int, default=6)
    ap.add_argument("--lexical", action="store_true", help="sem busca vetorial")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    motor = carregar_motor(com_llm=False, com_vetores=not args.lexical)
    casos = json.loads(GOLDEN.read_text(encoding="utf-8"))
    acertos = 0
    for caso in casos:
        hits = motor.retriever.retrieve(caso["pergunta"], k=args.k)
        achados = [f"{h.chunk.doc_id}:{h.chunk.meta['numero']}" for h in hits]
        ok = any(e in achados for e in caso["esperado"])
        acertos += ok
        if args.verbose or not ok:
            print(("OK   " if ok else "ERRO ") + caso["pergunta"])
            if not ok:
                print("     esperado:", caso["esperado"], "| veio:", achados[:4])
    print(f"\nhit@{args.k}: {acertos}/{len(casos)} ({acertos / len(casos):.0%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
