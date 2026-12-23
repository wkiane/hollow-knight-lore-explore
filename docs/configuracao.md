# Configuração

Guia de referência. Para subir o projeto, siga o [README](../README.md#como-rodar).

Todos os comandos rodam na raiz do projeto. O projeto foi testado no Linux.

## Execução

`make dev` liga os bancos, espera responderem, instala o frontend se faltar, aplica as migrations e sobe a API (http://localhost:3100) e o frontend (http://localhost:5180). `Ctrl+C` para os dois. Se um cair, o outro também para.

### Rodar em dois terminais

Alternativa ao `make dev`, depois do `make setup`. No macOS, `make dev` pode falhar, porque usa `ss` e `wait -n`.

Terminal 1, bancos e API:

```bash
make services
make -C backend migrate-up
make -C backend run
```

Terminal 2, frontend:

```bash
npm --prefix frontend install
npm --prefix frontend run dev
```

`make -C backend run` não aplica migrations. Por isso o `migrate-up` vem antes.

Se você subir a API sem o `make`, passe `--no-proxy-headers` ao uvicorn. A flag é obrigatória: sem ela, o uvicorn aceita o `X-Forwarded-For` de conexões da própria máquina, e o IP do [limite de perguntas](chat.md#limite-de-perguntas) pode ser falsificado. `make dev` e `make -C backend run` já passam a flag.

### Conferir se a API está no ar

```bash
curl -i http://localhost:3100/api/health
```

Esperado: `200` com `{"status":"ok","checks":{"database":"ok","redis":"ok"}}`. Se Postgres ou Redis estiverem fora, vem `503` com `"status":"degraded"`.

A documentação interativa fica em http://localhost:3100/docs.

A API sobe mesmo sem o banco. Se aparecer `"database":"down"`:

1. Veja os containers com `docker compose ps`.
2. Suba os bancos com `make services`.
3. Compare a `DATABASE_URL` do `backend/.env` com a do `backend/.env.example`.

### Portas

| Porta | Quem usa |
|---|---|
| 3100 | API |
| 5180 | frontend |
| 5434 | Postgres |
| 6381 | Redis |

Todas escutam só em `127.0.0.1`. `make dev` checa apenas 3100 e 5180. Para ver quem usa cada uma:

```bash
ss -ltnp | grep -E ':(3100|5180|5434|6381) '
```

O `ss` só mostra o processo de outro usuário com `sudo`. Se a porta for de um container, veja qual com:

```bash
docker ps
```

### Depois de atualizar o projeto

`make dev` aplica as migrations, mas só instala o frontend se `frontend/node_modules` não existir. Depois de um `git pull`:

```bash
npm --prefix frontend install
make dev
```

## Bancos

O `docker-compose.yml` sobe o Postgres e o Redis. Os dois bancos, `hollow_knight_lore_explore` (dev) e `hollow_knight_lore_explore_test` (testes), são criados sozinhos.

A senha do Postgres é simples (`postgres`). Serve só para uso local.

Clones diferentes do projeto, na mesma máquina, usam os mesmos containers e dados.

### Desligar os bancos

`Ctrl+C` para a API e o frontend, mas os bancos continuam ligados. Para desligar:

```bash
docker compose down
```

Os dados ficam guardados.

### Apagar os dados

**Não tem volta.** Apaga conversas, trechos da wiki e o Redis:

```bash
docker compose down -v
```

Depois, rode `make setup` e [importe a wiki](../README.md#como-rodar) de novo (passo 4).

## Variáveis do backend

O `backend/.env` nasce de `backend/.env.example` (o `make setup` cria, se não existir). Ele fica fora do git.

| Variável | Para quê |
|---|---|
| `APP_PORT` | porta da API (3100). Vale no `make run` e no `make dev` |
| `DATABASE_URL` | banco de dev |
| `TEST_DATABASE_URL` | banco de testes, usado por `make test` |
| `REDIS_ADDR` | endereço do Redis |
| `REDIS_PREFIX` | prefixo de chaves e filas do Redis |
| `CORS_ORIGINS` | opcional. Lista separada por vírgula. Padrão `http://localhost:5180`. `*` é recusado |
| `OPENCODE_API_KEY` | chave do OpenCode Go (segredo) |
| `LLM_MODEL` | modelo da IA. Em uso: `deepseek-v4.1-flash` |
| `CHAT_LIMIT_PER_MINUTE` | opcional. Perguntas por IP, por minuto. Padrão 10 |
| `CHAT_LIMIT_PER_DAY` | opcional. Perguntas por IP, por dia. Padrão 200 |
| `CHAT_LIMIT_GLOBAL_PER_DAY` | opcional. Perguntas de todos juntos, por dia. Padrão 1000 |

Os três [limites](chat.md#limite-de-perguntas) aceitam inteiros a partir de 1. Com 0 ou texto, a API não sobe.

Sem `OPENCODE_API_KEY` ou `LLM_MODEL`, a API sobe e só o chat responde 503. A URL do provedor está fixa em `backend/app/services/llm.py`.

Mudou o `.env`? Reinicie a API.

`make dev` checa e mostra sempre a porta 3100. Se você mudar `APP_PORT`, ajuste também o `VITE_API_URL` do frontend.

### Chave no shell e no `.env`

Se há outra `OPENCODE_API_KEY` no ambiente do shell (ex.: `~/.bashrc`):

- Com `make dev` ou `make -C backend run`, vale a do `.env`.
- Subindo a API sem o `make`, a variável do ambiente vence o `.env`. O chat pode falhar com 401.

### `.env` antigo

Um `backend/.env` criado antes do `docker-compose.yml` aponta para outras portas e senha. O `make setup` não sobrescreve o arquivo.

Abra o `backend/.env` e copie do `backend/.env.example` as linhas `APP_PORT`, `DATABASE_URL`, `TEST_DATABASE_URL`, `REDIS_ADDR`, `CORS_ORIGINS` e `LLM_MODEL`. Mantenha a sua chave. Depois:

```bash
make setup
```

Os bancos novos começam vazios: importe a wiki de novo. Se você tem um `frontend/.env`, use `VITE_API_URL=http://localhost:3100/api`.

## Frontend

O `frontend/.env` é opcional, criado a partir de `frontend/.env.example`. Só é preciso se a API estiver em outro endereço.

| Variável | Padrão | Para quê |
|---|---|---|
| `VITE_API_URL` | `http://localhost:3100/api` | base das chamadas à API |

## Importação da wiki

O passo a passo e a lista de páginas estão no [README](../README.md#como-rodar).

```bash
make -C backend import-wiki
```

- Lê todos os `.xml` de `backend/data/raw/`. A pasta fica fora do git.
- Exporte só a revisão atual. Com a mesma página em dois arquivos, vale a revisão mais nova.
- Substitui todos os trechos de uma vez, sem duplicar. As conversas salvas ficam.
- Para acrescentar páginas, mantenha os `.xml` antigos na pasta e junte o novo.
- Redirecionamentos e páginas de desambiguação são ignorados. Use o título final da página.
- Sem nenhuma página com conteúdo, o banco não muda.
- Também cria as tabelas, se faltarem.
