"""Garante que cada PDF foi lido por inteiro e sem perder perguntas."""
import re

import pytest

CONTAGENS = {"simei": 48, "portal_mei": 364, "irpf_2024": 715, "dirf_2025": 78}


@pytest.mark.parametrize("doc_id,esperado", CONTAGENS.items())
def test_quantidade_de_perguntas(qas_por_doc, doc_id, esperado):
    assert len(qas_por_doc[doc_id]) == esperado


@pytest.mark.parametrize("doc_id", CONTAGENS)
def test_sem_respostas_vazias_e_numeros_unicos(qas_por_doc, doc_id):
    qas = qas_por_doc[doc_id]
    assert all(len(q.resposta) >= 20 for q in qas)
    numeros = [q.numero for q in qas]
    assert len(numeros) == len(set(numeros))


def test_irpf_numeracao_sequencial_inclui_pergunta_com_erro_de_digitacao(qas_por_doc):
    numeros = [q.numero for q in qas_por_doc["irpf_2024"]]
    assert numeros == [f"{n:03d}" for n in range(1, 716)]          # inclui 082 ("0820" na fonte)


def test_portal_sequencia_e_blocos_duplicados_removidos(qas_por_doc):
    numeros = [int(q.numero) for q in qas_por_doc["portal_mei"]]
    assert numeros == list(range(1, 365))


def test_portal_pergunta_longa_com_contextualizacao(qas_por_doc):
    q = next(q for q in qas_por_doc["portal_mei"] if q.numero == "201")
    assert "segurado especial" in q.pergunta and "Em suma" in q.pergunta
    assert q.resposta.startswith("Sim.")


def test_simei_conteudo_chave(qas_por_doc):
    q = next(q for q in qas_por_doc["simei"] if q.numero == "3.9")
    assert "último dia de maio" in q.resposta
    assert q.secao.startswith("Obrigações tributárias")
    q12 = next(q for q in qas_por_doc["simei"] if q.numero == "1.2")
    assert "R$ 81.000,00" in q12.resposta


def test_simei_sem_ruido_de_pagina(qas_por_doc):
    assert all("Voltar ao Sumário" not in q.resposta for q in qas_por_doc["simei"])


def test_dirf_pergunta_em_varias_linhas_e_prazo(qas_por_doc):
    q = next(q for q in qas_por_doc["dirf_2025"] if q.numero == "18.1")
    assert q.pergunta.endswith("Como resolvo este erro?")
    prazo = next(q for q in qas_por_doc["dirf_2025"] if q.numero == "2.1")
    assert "28 de fevereiro de 2025" in prazo.resposta


def test_irpf_sem_ruido_de_navegacao(qas_por_doc):
    assert all("Retorno ao sumário" not in q.resposta for q in qas_por_doc["irpf_2024"])
    q = next(q for q in qas_por_doc["irpf_2024"] if q.numero == "001")
    assert "30.639,90" in q.resposta
    assert not re.search(r"\n\d{1,3}$", q.resposta)               # número de página não vaza
