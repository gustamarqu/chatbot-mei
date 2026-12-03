import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mei_bot.catalog import DOCUMENTOS
from mei_bot.chunking import montar_chunks
from mei_bot.parsers import parse_documento


@pytest.fixture(scope="session")
def qas_por_doc():
    return {d.id: parse_documento(d) for d in DOCUMENTOS}


@pytest.fixture(scope="session")
def chunks(qas_por_doc):
    return montar_chunks([q for lista in qas_por_doc.values() for q in lista])
