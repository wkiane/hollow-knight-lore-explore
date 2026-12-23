---
name: nova-migration
description: Cria migration com Alembic no backend deste projeto (upgrade e downgrade) e aplica nos bancos de dev e teste. Use sempre que precisar criar ou alterar tabela, coluna, índice ou constraint.
---

# Nova migration

Rode tudo dentro de `backend/`.

## Passos

1. Crie ou altere o model em `app/models/<nome>.py` e importe-o em `app/models/__init__.py`, no fim do arquivo (sem isso o Alembic não enxerga a tabela).
2. Gere a migration a partir da diferença entre os models e o banco de dev:
   ```bash
   make migrate-up
   uv run alembic revision --autogenerate -m "<nome_em_snake_case>"
   ```
3. Leia o arquivo gerado em `alembic/versions/`. O autogenerate não detecta renomeação (vira drop + add, que perde dados) nem mudança de `CHECK`. Corrija à mão.
4. Teste ida e volta no banco de teste:
   ```bash
   set -a; . ./.env; set +a
   DATABASE_URL="$TEST_DATABASE_URL" uv run alembic upgrade head
   DATABASE_URL="$TEST_DATABASE_URL" uv run alembic downgrade -1
   DATABASE_URL="$TEST_DATABASE_URL" uv run alembic upgrade head
   ```
5. Aplique no banco de dev: `make migrate-up`.
6. Confirme que model e banco batem: `uv run alembic check`.

## Regras

- Nunca edite uma migration que já foi para o `main`. Crie uma nova.
- Nomes: `create_users`, `add_phone_to_users`, `add_index_users_email`.
- Toda tabela: `id` `BigInteger` como chave primária, `created_at` e `updated_at` `DateTime(timezone=True)` com `server_default=func.now()`.
- Foreign key sempre com índice e com `ondelete` explícito.
- Coluna `NOT NULL` nova em tabela existente: inclua `server_default` ou faça em duas migrations.
- O schema vem só das migrations. Não use `Base.metadata.create_all`.

## Bancos

- Dev: `hollow_knight_lore_explore`. Teste: `hollow_knight_lore_explore_test`.
- Ambos no Postgres do `docker-compose.yml`. URLs em `backend/.env`.
