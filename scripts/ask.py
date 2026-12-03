"""Pergunta pelo terminal (útil para depurar sem abrir o Streamlit).

  python scripts/ask.py "Qual o prazo da DASN-Simei?"
  python scripts/ask.py --sem-llm "prazo da DASN-Simei"     # só mostra os trechos recuperados
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mei_bot.pipeline import carregar_motor
from mei_bot.prompts import citacao


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pergunta")
    ap.add_argument("--sem-llm", action="store_true")
    ap.add_argument("--lexical", action="store_true")
    args = ap.parse_args()

    motor = carregar_motor(com_llm=not args.sem_llm, com_vetores=not args.lexical)
    preparo = motor.preparar(args.pergunta)
    print("Trechos recuperados:")
    for n, h in enumerate(preparo.hits, 1):
        print(f"  [{n}] {citacao(h)} | {h.chunk.meta['pergunta'][:80]}")
    if not args.sem_llm:
        print("\nResposta:\n")
        for pedaco in motor.responder(preparo):
            print(pedaco, end="", flush=True)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
