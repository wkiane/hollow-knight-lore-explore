# Hollow Knight Lore Explore

Chat com IA sobre a lore de Hollow Knight. API em Python + FastAPI e interface em React + TypeScript + Tailwind.

Você pergunta, a IA busca trechos da wiki no Postgres, responde só com base neles e cita as fontes.

## O chat

A tela `/` (http://localhost:5180) é o chat:

- Comece por uma das perguntas sugeridas ou escreva a sua (até 1000 caracteres). Enter envia; Shift+Enter quebra a linha.
- A resposta chega aos poucos. Antes dela, a tela mostra o que a IA está buscando.
- Os números no texto são citações. Clique em um para abrir o trecho usado.
- A lista de fontes traz o link da página na wiki, o trecho em inglês e a licença.
- Abaixo do texto de cada resposta concluída aparecem os tokens gastos: "4.522 tokens · 4.210 de entrada · 312 de saída". Detalhes em [docs/conversas.md](docs/conversas.md#tokens-por-resposta).
- "Parar" interrompe a resposta. "Tentar de novo" aparece na última pergunta, se ela falhou ou foi interrompida. "Nova conversa" começa outra; as salvas continuam na lista.

### Nomes em português

Para as respostas em português, o prompt manda a IA seguir um glossário fixo de nomes e deixar em inglês o nome fora da lista. É uma instrução, não uma garantia: o modelo pode descumprir. As traduções foram aprovadas pelo dono do projeto, mas **não são a lista oficial do jogo**: parte veio de guias em português, parte é escolha do projeto.

O glossário está no `SYSTEM_PROMPT`, em [backend/app/services/chat.py](backend/app/services/chat.py). Para mudar um nome:

1. Edite o glossário. Nome que fica em inglês vai na linha "Always in English".
2. Rode os testes, em `backend/`: `make test`. [backend/tests/test_chat.py](backend/tests/test_chat.py) confere alguns nomes do glossário. Se o nome trocado estiver lá, atualize o teste junto, senão `make test` falha.
3. Repita o eval, em `backend/` (gasta a cota da sua chave): `make eval MODELS="deepseek-v4.1-flash"`.

O servidor também apaga o parêntese que só repete o nome, como em "Hornet (Hornet)", antes de enviar o texto. Uma citação dentro dele é mantida.

## Conversas salvas

As conversas ficam no Postgres.

- A lista fica no painel lateral. No celular, o botão "Conversas" abre uma gaveta.
- Clique em uma conversa para reabrir e continuar.
- O ícone de lixeira apaga a conversa, depois de uma confirmação. Não tem volta.
- Cada conversa salva tem o endereço `/?c=<id>`. Recarregar a página não a perde.

Só respostas completas são salvas. Resposta com erro ou interrompida some ao recarregar. Detalhes em [docs/conversas.md](docs/conversas.md).

A API tem os endpoints `POST /api/chat` (resposta em streaming, por SSE), `GET /api/conversations`, `GET /api/conversations/{id}`, `DELETE /api/conversations/{id}`, `GET /api/search` e `GET /api/health`.

## Estrutura

- `backend/`: API (`app/{routes,services,models}`, `alembic/`, `tests/`).
- `frontend/`: Vite + React + TS + Tailwind.
- `docs/api-contract.md`: contrato da API entre os dois lados.

## Pré-requisitos

- [uv](https://docs.astral.sh/uv/) (instala o Python 3.13 sozinho), Node.js com npm e Docker.
- Postgres rodando no container `postgres` (porta 5432). Bancos: `hollow_knight_lore_explore` (dev) e `hollow_knight_lore_explore_test` (testes).
- Redis rodando no container `redis` (porta 6379).
- Uma chave do [OpenCode Go](https://opencode.ai/), o provedor da IA do chat.

Os dois bancos precisam existir. Para criar (só na primeira vez):

```bash
docker start postgres redis
docker exec postgres createdb -U postgres hollow_knight_lore_explore
docker exec postgres createdb -U postgres hollow_knight_lore_explore_test
```

Se o banco já existe, o `createdb` só avisa com um erro e não mexe nele.

## Como subir

1. Crie o `backend/.env` só se ele ainda não existir (`-n` não sobrescreve):

   ```bash
   cp -n backend/.env.example backend/.env
   ```

   Na primeira vez, troque `SENHA` pela senha real do Postgres em `DATABASE_URL` e em `TEST_DATABASE_URL`. Para ver a senha:

   ```bash
   docker exec postgres printenv POSTGRES_PASSWORD
   ```

   Nunca rode `cp` sem `-n` com o `.env` já preenchido: ele volta para a senha `SENHA` e a API passa a reportar banco fora do ar.

   Para o chat, preencha a chave em `OPENCODE_API_KEY`. O `LLM_MODEL` já vem no exemplo. Se o seu `.env` é antigo, acrescente as duas linhas à mão.

   | Variável | Para quê |
   |---|---|
   | `APP_PORT` | porta da API (3100) |
   | `DATABASE_URL` | banco de dev |
   | `TEST_DATABASE_URL` | banco de testes |
   | `REDIS_ADDR` | endereço do Redis |
   | `REDIS_PREFIX` | prefixo de chaves e filas |
   | `CORS_ORIGINS` | opcional; lista separada por vírgula; padrão `http://localhost:5180`; `*` é recusado |
   | `OPENCODE_API_KEY` | chave do OpenCode Go (segredo) |
   | `LLM_MODEL` | modelo da IA; em uso: `deepseek-v4.1-flash` |

   Sem `OPENCODE_API_KEY` ou `LLM_MODEL`, a API sobe normalmente e só o chat responde 503. A URL do provedor é a do OpenCode Go e está fixa em `backend/app/services/llm.py`.

2. Importe os textos da wiki. **Sem este passo o chat não tem o que citar.** Ele também cria as tabelas no banco de dev.

   1. Em [Special:Export](https://hollowknight.wiki/w/Special:Export), exporte as páginas desejadas, só com a revisão atual.
   2. Salve os `.xml` em `backend/data/raw/`. A pasta não vem no clone. Na raiz, crie com:

      ```bash
      mkdir -p backend/data/raw
      ```
   3. Na raiz, carregue no banco (rodar de novo substitui todos os trechos, sem duplicar; as conversas ficam):

      ```bash
      make services
      cd backend && make import-wiki
      ```

3. Na raiz, suba tudo de uma vez:

   ```bash
   make dev
   ```

   O comando liga os containers Postgres e Redis, espera o Postgres responder, instala as dependências que faltarem, aplica as migrations no banco de dev e sobe a API (http://localhost:3100) e o frontend (http://localhost:5180) juntos. Ctrl+C para os dois; se um cair, o outro também para. Se a porta 3100 ou 5180 já estiver em uso, ele avisa e não sobe.

   Alternativa, em dois terminais:

   ```bash
   docker start postgres redis   # ou: make services
   (cd backend && make migrate-up)              # cria ou atualiza as tabelas
   (cd backend && make run)                     # terminal 1: API
   (cd frontend && npm install && npm run dev)  # terminal 2: frontend
   ```

   O `make run` não aplica migrations. Rode `make migrate-up` antes, também depois de atualizar o código.

   A API sobe mesmo com o Postgres fora do ar; nesse caso `/api/health` responde 503. Para apontar o frontend para outra API, copie `frontend/.env.example` para `frontend/.env` e ajuste `VITE_API_URL` (padrão `http://localhost:3100/api`).

4. Confira:

   ```bash
   curl -i http://localhost:3100/api/health
   ```

   Esperado: `200` com `{"status":"ok","checks":{"database":"ok","redis":"ok"}}`. Se Postgres ou Redis cair, vem `503` com `"status":"degraded"` (cada check tem timeout de 2s). A documentação interativa da API fica em http://localhost:3100/docs.

   Depois abra http://localhost:5180 e faça uma pergunta.

## Textos da lore

Os textos vêm da [Hollow Knight Wiki](https://hollowknight.wiki/), sob [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). As falas do jogo são da Team Cherry. Os textos não ficam no git. Projeto de fã, sem vínculo com a Team Cherry.

Dá para buscar os trechos direto, sem IA. Os textos são em inglês, então busque em inglês:

```bash
curl 'http://localhost:3100/api/search?q=pale+king&limit=3'
```

Primeiro vêm os trechos com todos os termos. Se nenhum tiver todos, vêm os que têm parte deles.

## Problemas comuns

- `/api/health` com `database: down` e o Postgres no ar: a senha no `backend/.env` está errada (provavelmente ainda `SENHA`). Compare com a senha mostrada por `docker exec postgres printenv POSTGRES_PASSWORD`.
- Chat responde 503 (a tela diz que a IA não está configurada): falta `OPENCODE_API_KEY` ou `LLM_MODEL` no `backend/.env`. Preencha e reinicie a API.
- Chat falha com 401 no log, mesmo com o `.env` certo: há outra `OPENCODE_API_KEY` no ambiente do shell (ex.: `~/.bashrc`). Se a API sobe sem o `make`, a variável de ambiente vence o `.env`. Use `make dev` (na raiz) ou `make run` (em `backend/`), que usam a do `.env`.
- Chat falha e o banco é novo: faltou importar os textos (passo 2).
- Seus `.env` são anteriores à troca de portas: no `backend/.env`, mude `APP_PORT` para `3100` e `CORS_ORIGINS` para `http://localhost:5180`. Se você tem um `frontend/.env`, mude `VITE_API_URL` para `http://localhost:3100/api`.
- A tela diz "Não deu para carregar as conversas": confira se a API está no ar. Se você subiu com `make run`, rode `make migrate-up` em `backend/`.
- "Porta já em uso" no `make dev`: pare o processo antigo. Descubra qual é com `ss -ltnp | grep :5180` (ou `:3100`).

## Limitações

- A IA pode errar detalhes. Confira nas fontes.
- Não há login. Quem acessa o app vê todas as conversas e pode apagá-las.
- A API não tem limite de uso. Se for publicada, qualquer visitante pode gastar a cota da sua chave.
- A lista mostra as 100 conversas atualizadas mais recentemente.

## Como testar

Na raiz, backend e frontend juntos:

```bash
make test
make lint   # lint e tipos
```

Separados:

Backend (em `backend/`):

```bash
make test         # aplica as migrations no banco de teste e roda o pytest
make lint         # Ruff e mypy
make format       # formata e corrige o que der
make migrate-up   # aplica as migrations no banco de dev
```

Frontend (em `frontend/`):

```bash
npm test
npm run lint
npm run typecheck
npm run build
```

## Evals

O projeto usa só o `deepseek-v4.1-flash` no chat, escolhido pelos evals. Para avaliá-lo, rode em `backend/` (gasta a cota da sua chave):

```bash
make eval MODELS="deepseek-v4.1-flash"
```

Para comparar com outro modelo:

```bash
make eval MODELS="deepseek-v4.1-flash mimo-v2.6-flash"
```

Opções, relatório e custo em [docs/evals.md](docs/evals.md).

## Agentes e skills

Os agentes e as skills ficam em `.claude/`. Frontend e backend usam a skill `ponytail` (menor mudança completa) em `.claude/skills/`, e a revisão usa `ponytail-review`.

## Contrato da API

Formato de respostas, erros e endpoints: [docs/api-contract.md](docs/api-contract.md).
