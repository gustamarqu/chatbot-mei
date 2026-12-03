from mei_bot.chunking import MAX_CHARS, dividir_texto


def test_texto_curto_nao_e_dividido():
    assert dividir_texto("abc") == ["abc"]


def test_divisao_respeita_limite_e_nao_perde_conteudo():
    texto = "\n".join(f"Linha {i} " + "x" * 80 for i in range(100))
    partes = dividir_texto(texto, max_chars=500, overlap=100)
    assert len(partes) > 1 and all(len(p) <= 500 for p in partes)
    for i in range(100):
        assert any(f"Linha {i} " in p for p in partes)


def test_linha_gigante_e_quebrada_em_frases():
    texto = "Frase número um. " * 400
    assert all(len(p) <= 400 for p in dividir_texto(texto, max_chars=400, overlap=50))


def test_todos_os_chunks_carregam_pergunta_e_cabem_no_limite(chunks):
    assert len(chunks) > 1200
    assert all("Pergunta:" in c.texto and c.meta["pergunta"] in c.texto for c in chunks)
    assert max(len(c.texto) for c in chunks) < MAX_CHARS + 600
    assert len({c.id for c in chunks}) == len(chunks)


def test_partes_de_resposta_longa_indicam_posicao(chunks):
    longos = [c for c in chunks if c.meta["partes"] > 1]
    assert longos and all(f"parte {c.meta['parte']} de {c.meta['partes']}" in c.texto for c in longos)
