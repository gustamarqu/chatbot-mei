from mei_bot.lexical import BM25, tokenizar


def test_tokenizar_remove_acentos_stopwords_e_plural():
    assert tokenizar("As declarações do MEI") == ["declaracao", "mei"]
    assert "de" not in tokenizar("prazo de entrega")


def test_numeros_com_separador_de_milhar():
    assert "81000" in tokenizar("limite de R$ 81.000,00")


def test_siglas_com_hifen_viram_dois_termos():
    assert tokenizar("DASN-Simei") == ["dasn", "simei"]


def test_bm25_prefere_documento_com_termo_raro():
    docs = [tokenizar(t) for t in ["prazo de entrega da dirf", "prazo de pagamento do das", "outro assunto qualquer"]]
    bm = BM25(docs)
    assert bm.buscar(tokenizar("dirf"), k=3)[0][0] == 0
    assert bm.buscar(tokenizar("xyz"), k=3) == []


def test_bm25_respeita_documentos_permitidos():
    bm = BM25([tokenizar("das mensal"), tokenizar("das anual")])
    assert [i for i, _ in bm.buscar(tokenizar("das"), permitidos={1})] == [1]


def test_sigla_das_nao_e_descartada():
    assert tokenizar("Quanto custa o DAS?") == ["quanto", "custa", "das"] or "das" in tokenizar("Quanto custa o DAS?")
