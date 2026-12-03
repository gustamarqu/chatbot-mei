# Publicando o projeto no GitHub

Passo a passo para quem está começando com Git. Os comandos funcionam no terminal do VS Code, no PowerShell, no Prompt de Comando e no Terminal do macOS/Linux.

## 0. Antes de tudo: a chave da API

O arquivo `.env` contém sua `GROQ_API_KEY` e **nunca** deve ir para o Git. O `.gitignore` do projeto já o exclui, mas confira no passo 4.

## 1. Instalar e configurar o Git (uma vez só)

```bash
git --version                       # se der erro, instale em https://git-scm.com/downloads
git config --global user.name  "Seu Nome"
git config --global user.email "seu-email@exemplo.com"   # o mesmo e-mail da sua conta do GitHub
```

## 2. Criar o repositório vazio no GitHub

1. Entre em https://github.com/new
2. Em **Repository name** use, por exemplo, `chatbot-mei`.
3. Escolha **Public** ou **Private**.
4. **Não** marque "Add a README", "Add .gitignore" nem "Choose a license" (o projeto já tem esses arquivos).
5. Clique em **Create repository** e copie a URL que aparece (algo como `https://github.com/SEU-USUARIO/chatbot-mei.git`).

## 3. Iniciar o Git na pasta do projeto

Abra o terminal **dentro da pasta `chatbot-mei`** e rode:

```bash
git init -b main
git add .
```

## 4. Conferir o que vai ser enviado (importante)

```bash
git status
```

Você deve ver `app.py`, `mei_bot/`, `data/pdfs/`, `tests/`, `README.md` etc. Você **não** deve ver `.env`, `chroma_db/`, `.cache/` nem `.venv/`.

Confirmação extra de que nenhuma chave foi parar no commit:

```bash
git ls-files | grep -E "(^|/)\.env$"      # não deve imprimir nada
git grep -n -E "gsk_[A-Za-z0-9]{20,}"       # não deve imprimir nada (chaves da Groq começam com gsk_)
```

No Windows PowerShell, troque o `grep` por: `git ls-files | Select-String "\.env$"`.

## 5. Primeiro commit

```bash
git commit -m "Assistente MEI: chatbot RAG com 4 documentos oficiais"
```

## 6. Conectar ao GitHub e enviar

```bash
git remote add origin https://github.com/SEU-USUARIO/chatbot-mei.git
git push -u origin main
```

**Autenticação.** O GitHub não aceita mais a senha da conta no `git push`. Duas formas simples:

- **GitHub CLI (mais fácil):** instale em https://cli.github.com, rode `gh auth login` e depois repita o `git push`.
- **Token de acesso:** em GitHub > Settings > Developer settings > Personal access tokens, gere um token com permissão `repo` e use-o no lugar da senha quando o terminal pedir.

Recarregue a página do repositório: os arquivos devem aparecer, e o README já é exibido com o diagrama.

## 7. Dia a dia

```bash
git status                      # o que mudou
git add .                       # prepara as mudanças
git commit -m "Descreva o que mudou"
git push                        # envia
```

Boas práticas:

- Commits pequenos, com mensagem que explique o motivo da mudança.
- Rode `python -m pytest` antes de enviar. O GitHub Actions (`.github/workflows/tests.yml`) também roda os testes a cada push, e o resultado aparece na aba **Actions**.
- Para testar uma ideia sem mexer na versão estável: `git switch -c minha-ideia`, trabalhe, e depois abra um Pull Request no GitHub.

## Se a chave vazar

Se você commitou o `.env` ou colou a chave em algum arquivo, mesmo que depois apague:

1. **Revogue a chave agora** em https://console.groq.com/keys e crie outra. Esse é o passo que realmente resolve.
2. Remover do histórico do Git é um passo extra (ferramenta `git filter-repo`), mas só a revogação garante a segurança.

## Publicar o app na web

Com o repositório no GitHub, siga a seção "Publicar na web" do `README.md` (Streamlit Community Cloud). A chave é cadastrada em **Secrets** no painel do Streamlit, nunca no repositório.
