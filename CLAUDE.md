# Hollow Knight Lore Explore

## Estrutura

- `frontend/`: interface. Dono: agente `frontend`.
- `backend/`: API e dados. Dono: agente `backend`.
- `docs/api-contract.md`: contrato entre os dois. Dono: agente `lider`.
- `README.md` e resto de `docs/`: Dono: agente `docs`.

## Agentes (`.claude/agents/`)

- `lider`: roda como agente principal (via `.claude/settings.json`). Planeja, delega e faz merge.
- `frontend`, `backend` e `docs`: subagentes. Cada tarefa roda num git worktree próprio e termina com um commit no branch do worktree.
- `revisor`: subagente só de leitura. Revisa cada branch antes do merge.

Fluxo: contrato → implementar → revisar → merge → documentar → revisar → merge.

## Stack

- Backend: Python 3.13 + FastAPI, SQLAlchemy assíncrono, Alembic e `uv`. TDD (teste antes da feature). Testes obrigatórios em services e rotas.
- Frontend: React + TypeScript + Tailwind. Um componente por arquivo, chamadas de API só em `services/`, context + reducer só quando props não bastam.
- Postgres e Redis: `docker-compose.yml` (`make services`), só em `127.0.0.1`, portas 5434 e 6381. O `backend/.env` diz quais a API usa; um `.env` antigo pode apontar para os containers `postgres` (5432) e `redis` (6379).
- Bancos: `hollow_knight_lore_explore` e, para testes, `hollow_knight_lore_explore_test`.
- Redis: limite de perguntas do `/api/chat` (`app/services/rate_limit.py`; sem Redis, o chat recusa perguntas) e `/api/health`. Toda chave ou fila começa com `REDIS_PREFIX`.
- Teste manual sem gastar cota da IA: `OPENCODE_API_KEY=` vazia não desliga a IA, porque a do `.env` vale. Crie a app com `Settings(_env_file=None, opencode_api_key=None, ...)`.
- Credenciais em `backend/.env` (fora do git). `.worktreeinclude` copia o `.env` para cada worktree.

## Skills do projeto (`.claude/skills/`)

- `nova-feature` (lider), `python-tdd`, `nova-migration` (backend), `novo-recurso-front`, `frontend-design` (frontend), `webapp-testing` (frontend, revisor)
- `ponytail` (frontend e backend: menor mudança completa) e `ponytail-review` (critérios do revisor). Origem: github.com/DietrichGebert/ponytail (MIT)
- Playwright: `~/.venvs/playwright/bin/python`

## Regras gerais

- Cada agente só edita a própria pasta.
- Mudanças de API passam primeiro pelo contrato.
- Commits no formato `<area>: <resumo>` (ex: `backend: rota de login`).
