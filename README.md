# Hollow Knight Lore Explore

Explorador da lore de Hollow Knight: API em Python + FastAPI e interface em React + TypeScript + Tailwind. O projeto está no começo. Hoje existe um endpoint, `GET /api/health`, e uma tela `/` que mostra o status da API.

## Estrutura

- `backend/`: API (`app/{routes,services,models}`, `alembic/`, `tests/`).
- `frontend/`: Vite + React + TS + Tailwind.
- `docs/api-contract.md`: contrato da API entre os dois lados.

## Pré-requisitos

- [uv](https://docs.astral.sh/uv/) (instala o Python 3.13 sozinho), Node.js com npm e Docker.
- Postgres rodando no container `postgres` (porta 5432). Bancos: `hollow_knight_lore_explore` (dev) e `hollow_knight_lore_explore_test` (testes).
- Redis rodando no container `redis` (porta 6379).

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

   | Variável | Para quê |
   |---|---|
   | `APP_PORT` | porta da API (3000) |
   | `DATABASE_URL` | banco de dev |
   | `TEST_DATABASE_URL` | banco de testes |
   | `REDIS_ADDR` | endereço do Redis |
   | `REDIS_PREFIX` | prefixo de chaves e filas |
   | `CORS_ORIGINS` | opcional; lista separada por vírgula; padrão `http://localhost:5173`; `*` é recusado |

2. Na raiz, suba tudo de uma vez:

   ```bash
   make dev
   ```

   O comando liga os containers Postgres e Redis, instala as dependências que faltarem e sobe a API (http://localhost:3000) e o frontend (http://localhost:5173) juntos. Ctrl+C para os dois; se um cair, o outro também para. Se a porta 3000 ou 5173 já estiver em uso, ele avisa e não sobe.

   Alternativa, em dois terminais:

   ```bash
   docker start postgres redis   # ou: make services
   cd backend && make run                   # API
   cd frontend && npm install && npm run dev  # frontend
   ```

   A API sobe mesmo com o Postgres fora do ar; nesse caso `/api/health` responde 503. Para apontar o frontend para outra API, copie `frontend/.env.example` para `frontend/.env` e ajuste `VITE_API_URL` (padrão `http://localhost:3000/api`).

3. Confira:

   ```bash
   curl -i http://localhost:3000/api/health
   ```

   Esperado: `200` com `{"status":"ok","checks":{"database":"ok","redis":"ok"}}`. Se Postgres ou Redis cair, vem `503` com `"status":"degraded"` (cada check tem timeout de 2s). A documentação interativa da API fica em http://localhost:3000/docs. A tela `/` mostra: ok, degradada (com a dependência que caiu) ou fora do ar.

## Problemas comuns

- `/api/health` com `database: down` e o Postgres no ar: a senha no `backend/.env` está errada (provavelmente ainda `SENHA`). Compare com a senha mostrada por `docker exec postgres printenv POSTGRES_PASSWORD`.
- "Porta já em uso" no `make dev`: pare o processo antigo. Descubra qual é com `ss -ltnp | grep :5173` (ou `:3000`).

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

## Agentes e skills

Os agentes e as skills ficam em `.claude/`. Frontend e backend usam a skill `ponytail` (menor mudança completa) em `.claude/skills/`, e a revisão usa `ponytail-review`.

## Contrato da API

Formato de respostas, erros e endpoints: [docs/api-contract.md](docs/api-contract.md).
