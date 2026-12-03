"""Fluxo completo com um LLM de mentira (sem rede, sem modelos)."""
from types import SimpleNamespace

from mei_bot.pipeline import Motor
from mei_bot.retrieval import HybridRetriever
from mei_bot.settings import Settings


class LLMFalso:
    def __init__(self, texto="Resposta de teste."):
        self.texto, self.chamadas = texto, []

    def invoke(self, prompt):
        self.chamadas.append(prompt)
        return SimpleNamespace(content="Qual o prazo para entregar a DASN-Simei?")

    def stream(self, mensagens):
        self.chamadas.append(mensagens)
        for palavra in self.texto.split(" "):
            yield SimpleNamespace(content=palavra + " ")


def _motor(chunks, llm_resposta=None, llm_reescrita=None):
    return Motor(Settings(), HybridRetriever(chunks), llm_resposta or LLMFalso(), llm_reescrita)


def test_cumprimento_nao_consulta_documentos_nem_modelo(chunks):
    llm = LLMFalso()
    motor = _motor(chunks, llm)
    preparo = motor.preparar("Oi")
    assert preparo.resposta_fixa and not preparo.hits
    assert "Assistente MEI" in "".join(motor.responder(preparo))
    assert llm.chamadas == []


def test_pergunta_simples_monta_mensagens_com_contexto_e_fontes(chunks):
    motor = _motor(chunks)
    preparo = motor.preparar("Qual o prazo para entregar a DASN-Simei?")
    papeis = [p for p, _ in preparo.mensagens]
    assert papeis == ["system", "human"]
    assert "<contexto>" in preparo.mensagens[-1][1] and "DASN-Simei" in preparo.mensagens[-1][1]
    assert any(h.chunk.doc_id == "simei" and h.chunk.meta["numero"] == "3.9" for h in preparo.hits)
    assert "".join(motor.responder(preparo)).strip() == "Resposta de teste."


def test_pergunta_de_acompanhamento_e_reescrita_com_o_historico(chunks):
    reescrita = LLMFalso()
    motor = _motor(chunks, llm_reescrita=reescrita)
    historico = [
        {"role": "user", "content": "O que é a DASN-Simei?"},
        {"role": "assistant", "content": "É a declaração anual do MEI."},
    ]
    preparo = motor.preparar("e qual o prazo?", historico)
    assert preparo.pergunta_busca == "Qual o prazo para entregar a DASN-Simei?"
    assert "O que é a DASN-Simei?" in reescrita.chamadas[0]
    assert [p for p, _ in preparo.mensagens] == ["system", "human", "ai", "human"]
    assert any(h.chunk.meta["numero"] == "3.9" for h in preparo.hits)


def test_historico_e_limitado_aos_ultimos_turnos(chunks):
    motor = _motor(chunks)
    historico = []
    for i in range(10):
        historico += [{"role": "user", "content": f"pergunta {i}"}, {"role": "assistant", "content": f"resposta {i}"}]
    preparo = motor.preparar("limite do MEI", historico)
    assert len(preparo.mensagens) == 1 + 6 + 1          # system + 3 turnos + pergunta atual


def test_filtro_de_documentos_restringe_a_busca(chunks):
    preparo = _motor(chunks).preparar("prazo de entrega", doc_ids={"dirf_2025"})
    assert preparo.hits and {h.chunk.doc_id for h in preparo.hits} == {"dirf_2025"}
