from datetime import date

from mei_bot.chunking import Chunk
from mei_bot.prompts import formatar_contexto, prompt_sistema, resposta_fixa
from mei_bot.retrieval import Hit


def test_respostas_fixas():
    assert resposta_fixa("Oi!") is not None
    assert resposta_fixa("bom dia") is not None
    assert resposta_fixa("obrigado") is not None
    assert resposta_fixa("Oi, qual o limite do MEI?") is None


def test_prompt_traz_data_de_hoje():
    assert "01/12/2026" in prompt_sistema(date(2026, 12, 1))


def test_contexto_numera_trechos_e_inclui_aviso_de_vigencia():
    c = Chunk("dirf_2025:2.1:1", "Pergunta: x\nResposta: y",
              {"doc_id": "dirf_2025", "numero": "2.1", "pagina": 11, "pergunta": "x", "secao": "", "parte": 1, "partes": 1})
    texto = formatar_contexto([Hit(c, 1.0)])
    assert '<trecho id="1"' in texto and 'pergunta="2.1"' in texto and "EFD-Reinf" in texto


def test_contexto_vazio():
    assert "nenhum trecho" in formatar_contexto([])
