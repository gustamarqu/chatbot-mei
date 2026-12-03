# Assistente MEI

Chatbot em português que responde dúvidas sobre **MEI** (Simei, DAS, DASN-Simei), **imposto de renda de pessoa física** e **Dirf**, usando apenas documentos oficiais e mostrando, em cada resposta, de qual documento, pergunta e página a informação veio.

Construído com RAG (busca nos documentos + modelo de linguagem), Streamlit, ChromaDB e Groq.

## O que ele faz

- **Responde só com base nos PDFs.** Se a informação não está nos documentos, diz que não encontrou e indica onde confirmar.
- **Cita as fontes** (`[1]`, `[2]`) e lista documento, número da pergunta e página de cada trecho usado.
- **Avisa sobre vigência.** Cada documento tem versão e aviso (por exemplo, a Dirf 2025 foi substituída pela EFD-Reinf e pelo eSocial para fatos de 2025 em diante). O modelo recebe esses dados e alerta quando uma regra pode ter mudado.
- **Entende perguntas de acompanhamento.** "E se eu ultrapassar?" é reescrita como pergunta completa usando o histórico da conversa.
- **Busca híbrida.** Combina busca por significado (embeddings multilíngues) com busca por termos exatos (BM25), que acerta siglas como DASN-Simei, Dirf e DTE-SN.
- **Segue referências cruzadas.** Quando uma resposta diz "consulte a pergunta 335", esse trecho entra no contexto.
- **Permite escolher as fontes** na barra lateral.

## Como funciona

```mermaid
flowchart LR
    A[4 PDFs] --> B[Parsers por formato<br/>1.205 perguntas e respostas]
    B --> C[Chunks: pergunta + resposta<br/>1.492 trechos]
    C --> D[(ChromaDB<br/>embeddings E5)]
    C --> E[BM25 em memória]
    Q[Pergunta + histórico] --> R[Reescrita<br/>se for acompanhamento]
    R --> F{Busca híbrida<br/>RRF}
    D --> F
    E --> F
    F --> G[Prompt com trechos<br/>numerados + vigência]
    G --> H[LLM Groq<br/>streaming]
    H --> I[Resposta com citações]
```

Cada PDF tem um formato diferente de perguntas numeradas, então cada um tem seu parser (`mei_bot/parsers.py`). Em vez de cortar o texto a cada N caracteres, **cada pergunta com sua resposta vira um trecho**, e respostas longas são divididas em partes que repetem a pergunta. Isso mantém cada trecho compreensível sozinho.

## Fontes

| Documento | Órgão | Referência | Perguntas |
|---|---|---|---|
| MEI e Simei | Comitê Gestor do Simples Nacional | atualizado em 29/04/2025 | 48 |
| Portal do Empreendedor (MEI) | Governo Federal | compilado em fev/2026 | 364 |
| IRPF 2024 | Receita Federal | exercício 2024, ano-calendário 2023 | 715 |
| Dirf 2025 | Receita Federal | ano-calendário 2024 | 78 |

Os PDFs ficam em `data/pdfs/`.

## Instalação

Requisitos: Python 3.10 ou superior e uma chave gratuita da Groq (https://console.groq.com/keys).

```bash
# 1. Ambiente virtual
python -m venv .venv
source .venv/bin/activate          # Windows (PowerShell): .venv\Scripts\Activate.ps1

# 2. Dependências
pip install -r requirements.txt

# 3. Chave da API
cp .env.example .env               # Windows: copy .env.example .env
# edite o .env e preencha GROQ_API_KEY
```

## Executar

```bash
python -m streamlit run app.py
```

Na **primeira execução** o app baixa o modelo de embeddings (cerca de 470 MB) e indexa os 1.492 trechos, o que leva alguns minutos. O índice é salvo em `chroma_db/` e reaproveitado nas próximas vezes. Ele só é refeito se os PDFs, as regras de parsing, o modelo de embeddings ou o tamanho dos chunks mudarem.

Para preparar o índice antes de abrir o app:

```bash
python scripts/build_index.py
```

## Estrutura

```
app.py                  interface Streamlit
mei_bot/
  catalog.py            metadados e avisos de vigência de cada PDF
  parsers.py            um parser por formato de PDF
  pdf_text.py           extração e limpeza de texto
  chunking.py           pergunta + resposta -> trechos
  lexical.py            BM25 em Python puro
  retrieval.py          busca híbrida, reforço por documento, referências cruzadas
  index.py              índice vetorial (Chroma) com embeddings E5
  prompts.py            prompt do sistema e formatação do contexto
  llm.py                Groq: reescrita de pergunta e streaming
  pipeline.py           orquestra o fluxo completo
scripts/                build_index, evaluate, ask
tests/                  testes automatizados e perguntas de referência
data/pdfs/              documentos-fonte
```

## Testes e qualidade

```bash
pip install -r requirements-dev.txt
python -m pytest                      # parsers, chunking, BM25, busca e pipeline (sem rede)

python scripts/build_index.py --report   # confere a leitura dos PDFs
python scripts/evaluate.py --lexical     # recuperação só com BM25
python scripts/evaluate.py               # recuperação híbrida (precisa do modelo de embeddings)
python scripts/ask.py "Qual o prazo da DASN-Simei?"
```

`tests/golden_questions.json` tem perguntas com a resposta esperada. Use `scripts/evaluate.py` sempre que mudar chunking, modelo de embeddings ou pesos da busca, e acrescente novos casos quando encontrar uma pergunta que o bot errou.

## Configuração

Todas as opções são variáveis de ambiente (arquivo `.env`); só `GROQ_API_KEY` é obrigatória.

| Variável | Padrão | Para que serve |
|---|---|---|
| `GROQ_API_KEY` | | chave da API da Groq |
| `LLM_MODEL` | `openai/gpt-oss-120b` | modelo que escreve a resposta |
| `LLM_REWRITE_MODEL` | `llama-3.1-8b-instant` | modelo (menor) que reescreve perguntas de acompanhamento |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-small` | embeddings; `intfloat/multilingual-e5-base` é mais preciso e mais pesado (~1,1 GB) |
| `TOP_K` | `8` | trechos enviados ao modelo |
| `HISTORY_TURNS` | `3` | trocas de mensagens lembradas |
| `MIN_SIMILARITY` | `0` | se > 0, responde "não encontrei" quando a similaridade é baixa (calibre com `evaluate.py`) |
| `INDEX_DIR` | `chroma_db` | onde fica o índice |

## Publicar na web (Streamlit Community Cloud)

1. Envie o projeto ao GitHub (veja `docs/publicar-no-github.md`).
2. Em https://share.streamlit.io, crie um app apontando para o repositório e `app.py`.
3. Em **Settings > Secrets**, cadastre: `GROQ_API_KEY = "sua-chave"`.
4. Na primeira visita o app indexa os documentos; depois fica em cache enquanto o servidor estiver ativo.

## Atualizando ou incluindo documentos

1. Coloque o PDF em `data/pdfs/`.
2. Edite `mei_bot/catalog.py`: nome, órgão, versão, aviso de vigência e palavras-chave.
3. Se o formato for novo, crie um parser em `mei_bot/parsers.py` e registre em `PARSERS` (use os existentes como modelo).
4. Rode `python scripts/build_index.py --report` para conferir a contagem de perguntas e `python -m pytest`.

O índice é reconstruído automaticamente na próxima execução.

## Limitações conhecidas

- **Documentos de anos diferentes.** O IRPF é do exercício 2024 e a Dirf 2025 vale para o ano-calendário 2024. Regras, limites e tabelas de anos posteriores podem ser diferentes, e o assistente avisa disso. Para o ano corrente, substitua pelo PDF mais recente.
- **Valor em reais do DAS.** Os documentos trazem a fórmula (5% do salário mínimo mais R$ 1,00 de ICMS e/ou R$ 5,00 de ISS), mas não o valor do salário mínimo do ano. O assistente explica o cálculo e indica onde ver o valor atualizado, sem inventar números. Para respondê-lo diretamente, adicione um documento com os valores do ano.
- **Compilação do Portal do Empreendedor.** O arquivo informa ser um texto adaptado das perguntas frequentes do site, não o texto oficial. O assistente dá a ele menos autoridade que aos documentos da Receita e do CGSN.
- **Não é consultoria.** O assistente informa, mas não substitui contador, legislação ou os órgãos competentes.

## Licença

Código sob licença MIT (arquivo `LICENSE`). Os PDFs em `data/pdfs/` são documentos públicos publicados pelos respectivos órgãos e mantêm seus próprios termos.
