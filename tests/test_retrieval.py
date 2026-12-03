import json
from pathlib import Path

from mei_bot.chunking import Chunk
from mei_bot.retrieval import HybridRetriever, documentos_citados, referencias


def _chunk(doc, num, pergunta, resposta, secao="Tema"):
    return Chunk(
        id=f"{doc}:{num}:1",
        texto=f"Fonte: x\nTema: {secao}\nPergunta: {pergunta}\nResposta: {resposta}",
        meta={"chunk_id": f"{doc}:{num}:1", "doc_id": doc, "numero": num, "pergunta": pergunta,
              "secao": secao, "pagina": 1, "parte": 1, "partes": 1},
    )


def test_documentos_citados():
    assert documentos_citados("Qual o prazo da Dirf?") == {"dirf_2025"}
    assert {"simei", "portal_mei"} <= documentos_citados("Preciso pagar o DAS do MEI?")
    assert "irpf_2024" in documentos_citados("Como declaro no imposto de renda?")
    assert documentos_citados("bom dia") == set()


def test_referencias_cruzadas_irpf_e_simei():
    c = _chunk("irpf_2024", "010", "Pergunta?", "Consulte as perguntas 177 e 229. Veja também a pergunta 5.")
    assert referencias(c) == [("irpf_2024", "177"), ("irpf_2024", "229"), ("irpf_2024", "005")]
    s = _chunk("simei", "3.5", "Pergunta?", "Veja a Pergunta 6.1 e a pergunta 6.2.")
    assert referencias(s) == [("simei", "6.1"), ("simei", "6.2")]


def test_fusao_usa_vetorial_quando_o_lexical_nao_acha():
    chunks = [_chunk("simei", "1", "Tema alfa?", "texto sobre alfa"), _chunk("simei", "2", "Tema beta?", "texto sobre beta")]
    r = HybridRetriever(chunks, vector_search=lambda q, k, d: [("simei:2:1", 0.9), ("simei:1:1", 0.5)], k=2)
    hits = r.retrieve("zzzz sem termos em comum")
    assert [h.chunk.meta["numero"] for h in hits] == ["2", "1"]
    assert hits[0].sim == 0.9


def test_filtro_de_documentos():
    chunks = [_chunk("simei", "1", "das mensal?", "das"), _chunk("dirf_2025", "1", "das mensal?", "das")]
    r = HybridRetriever(chunks)
    assert {h.chunk.doc_id for h in r.retrieve("das", doc_ids={"dirf_2025"})} == {"dirf_2025"}


def test_expande_referencia_cruzada():
    chunks = [
        _chunk("irpf_2024", "001", "Quem declara?", "Veja a pergunta 002 para detalhes."),
        _chunk("irpf_2024", "002", "Detalhes?", "mais informações"),
    ]
    hits = HybridRetriever(chunks).retrieve("Quem declara")
    assert [(h.chunk.meta["numero"], h.origem) for h in hits] == [("001", "busca"), ("002", "referência")]


def test_limita_partes_da_mesma_pergunta():
    base = _chunk("simei", "1", "das?", "das")
    partes = [Chunk(id=f"simei:1:{i}", texto=base.texto, meta={**base.meta, "chunk_id": f"simei:1:{i}", "parte": i}) for i in (1, 2, 3)]
    hits = HybridRetriever(partes, max_partes_por_pergunta=2).retrieve("das")
    assert len(hits) == 2


def test_golden_set_lexical_nao_regride(chunks):
    """Piso de qualidade só com BM25 (o híbrido deve ficar acima disso)."""
    golden = json.loads((Path(__file__).parent / "golden_questions.json").read_text(encoding="utf-8"))
    r = HybridRetriever(chunks)
    chaves = {(c.doc_id, c.meta["numero"]) for c in chunks}
    acertos = 0
    for caso in golden:
        assert all(tuple(e.split(":")) in chaves for e in caso["esperado"]), caso
        achados = {f"{h.chunk.doc_id}:{h.chunk.meta['numero']}" for h in r.retrieve(caso["pergunta"], k=8)}
        acertos += any(e in achados for e in caso["esperado"])
    assert acertos / len(golden) >= 0.85
