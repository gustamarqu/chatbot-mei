"""Assistente MEI - interface web (Streamlit).

Executar:  python -m streamlit run app.py
"""

from __future__ import annotations

import logging
import os

import streamlit as st

from mei_bot.catalog import DOCUMENTOS, POR_ID
from mei_bot.prompts import EXEMPLOS, citacao
from mei_bot.settings import Settings, carregar_ambiente

carregar_ambiente()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")

st.set_page_config(page_title="Assistente MEI", page_icon="🧾", layout="centered")

ISENCAO = (
    "Informação de apoio baseada nos documentos listados na barra lateral. "
    "Não substitui a legislação nem a orientação de um contador."
)


# ---------------------------------------------------------------------------
# Carregamento (uma vez por servidor)
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner=False)
def obter_motor(_progresso=None):
    from mei_bot.pipeline import carregar_motor

    return carregar_motor(progresso=_progresso)


def preparar_motor():
    if not os.getenv("GROQ_API_KEY"):
        st.error(
            "A chave da API da Groq não foi encontrada. Crie o arquivo `.env` com `GROQ_API_KEY=...` "
            "(veja `.env.example`) ou, no Streamlit Cloud, cadastre em Settings > Secrets."
        )
        st.stop()
    try:
        with st.status("Preparando os documentos (só na primeira vez)...", expanded=True) as status:
            barra = st.progress(0.0, text="Lendo os PDFs e carregando o modelo de busca")

            def progresso(feito: int, total: int) -> None:
                barra.progress(feito / total, text=f"Indexando trechos: {feito} de {total}")

            motor = obter_motor(progresso)
            status.update(label="Documentos prontos", state="complete", expanded=False)
        return motor
    except Exception as erro:
        log.exception("Falha ao iniciar o motor")
        st.error(f"Não foi possível iniciar o assistente: {erro}")
        st.stop()


# ---------------------------------------------------------------------------
# Estado e componentes
# ---------------------------------------------------------------------------
def iniciar_estado() -> None:
    st.session_state.setdefault("mensagens", [])
    st.session_state.setdefault("filtro_docs", [d.id for d in DOCUMENTOS])


def nova_conversa() -> None:
    st.session_state.mensagens = []


def usar_exemplo(texto: str) -> None:
    st.session_state.pendente = texto


def barra_lateral(motor) -> None:
    with st.sidebar:
        st.subheader("Fontes consultadas")
        st.multiselect(
            "Buscar em",
            options=[d.id for d in DOCUMENTOS],
            format_func=lambda i: POR_ID[i].nome_curto,
            key="filtro_docs",
            help="Desmarque fontes para restringir a busca. Sem nenhuma selecionada, todas são usadas.",
        )
        for d in DOCUMENTOS:
            with st.expander(d.nome_curto):
                st.write(d.titulo)
                st.caption(f"{d.orgao}\n\nReferência: {d.referencia}\n\nTipo: {d.rotulo_tipo}")
                if d.aviso:
                    st.caption(f"Vigência: {d.aviso}")
        st.button("Nova conversa", on_click=nova_conversa, use_container_width=True)
        s: Settings = motor.settings
        with st.expander("Detalhes técnicos"):
            st.caption(
                f"Modelo de resposta: {s.modelo_resposta}\n\nEmbeddings: {s.modelo_embeddings}\n\n"
                f"Trechos indexados: {len(motor.retriever.chunks)}"
            )


def mostrar_fontes(hits) -> None:
    if not hits:
        return
    with st.expander(f"Fontes consultadas ({len(hits)})"):
        avisos: dict[str, str] = {}
        for n, h in enumerate(hits, start=1):
            doc = POR_ID[h.chunk.doc_id]
            extra = " (citado por outro trecho)" if h.origem == "referência" else ""
            st.markdown(f"**[{n}] {citacao(h)}**{extra}")
            st.caption(h.chunk.meta["pergunta"])
            if doc.aviso:
                avisos[doc.nome_curto] = doc.aviso
        for nome, aviso in avisos.items():
            st.caption(f"Vigência ({nome}): {aviso}")


def historico_para_motor() -> list[dict]:
    return [{"role": m["role"], "content": m["content"]} for m in st.session_state.mensagens]


def mostrar_historico() -> None:
    for msg in st.session_state.mensagens:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                mostrar_fontes(msg.get("hits"))


def tela_inicial() -> None:
    st.caption("Escolha uma pergunta para começar ou escreva a sua abaixo.")
    colunas = st.columns(2)
    for i, exemplo in enumerate(EXEMPLOS):
        colunas[i % 2].button(exemplo, key=f"ex_{i}", on_click=usar_exemplo, args=(exemplo,), use_container_width=True)


def atender(motor, pergunta: str) -> None:
    from mei_bot.llm import mensagem_de_erro

    historico = historico_para_motor()
    with st.chat_message("user"):
        st.markdown(pergunta)

    filtro = st.session_state.filtro_docs or [d.id for d in DOCUMENTOS]
    with st.chat_message("assistant"):
        try:
            with st.spinner("Buscando nos documentos..."):
                preparo = motor.preparar(pergunta, historico, doc_ids=filtro)
        except Exception:
            log.exception("Falha na busca")
            st.error("Não consegui buscar nos documentos agora. Tente novamente.")
            return

        if preparo.pergunta_busca.strip().lower() != pergunta.strip().lower():
            st.caption(f"Entendi a pergunta como: {preparo.pergunta_busca}")

        try:
            resposta = st.write_stream(motor.responder(preparo))
        except Exception as erro:
            log.exception("Falha ao gerar a resposta")
            st.error(mensagem_de_erro(erro))
            return
        mostrar_fontes(preparo.hits)

    st.session_state.mensagens.append({"role": "user", "content": pergunta})
    st.session_state.mensagens.append({"role": "assistant", "content": resposta, "hits": preparo.hits})


# ---------------------------------------------------------------------------
def main() -> None:
    iniciar_estado()
    st.title("Assistente MEI")
    st.write("Tire dúvidas sobre MEI, DAS, DASN-Simei, imposto de renda e Dirf com base em documentos oficiais.")

    motor = preparar_motor()
    barra_lateral(motor)

    mostrar_historico()
    if not st.session_state.mensagens:
        tela_inicial()

    pergunta = st.chat_input("Digite sua dúvida", max_chars=800)
    pergunta = pergunta or st.session_state.pop("pendente", None)
    if pergunta:
        atender(motor, pergunta)
    st.caption(ISENCAO)


main()
