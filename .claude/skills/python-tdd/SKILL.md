---
name: python-tdd
description: Ciclo TDD do backend Python + FastAPI + SQLAlchemy deste projeto, com modelos de teste para services (transação com rollback) e rotas (httpx). Use ANTES de escrever qualquer service, rota ou regra de negócio em backend/.
---

# TDD no backend

Ordem obrigatória por funcionalidade. Um commit por fase.

## 1. Red: teste primeiro

1. Escreva o teste em `tests/test_<recurso>.py`.
2. Rode `make test` e confirme que **falha pelo motivo certo** (função não existe, ou retorno errado). Erro de setup não conta.
3. Commit: `backend: teste <feature>`

## 2. Green: mínimo para passar

1. Implemente o mínimo.
2. `make test` passando.
3. Commit: `backend: <feature>`

## 3. Refactor

Limpe com os testes verdes e rode `make lint`. Se mudou algo, commit: `backend: refatora <feature>`.

---

## Sessão por requisição (crie uma vez se não existir)

Em `app/database.py`. As rotas recebem a sessão por aqui, e os testes trocam pela fixture `db`:

```python
async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(request.app.state.engine, expire_on_commit=False) as session:
        yield session
```

---

## Modelo: teste de service

Services são funções `async` que recebem `AsyncSession`. A fixture `db` (`tests/conftest.py`) desfaz tudo no fim, até o que teve commit.

```python
async def test_create_user(db: AsyncSession) -> None:
    user = await create_user(db, name="Ana", email="ana@example.com")

    assert user.id is not None


async def test_create_user_email_duplicado(db: AsyncSession) -> None:
    await create_user(db, name="Ana", email="ana@example.com")

    with pytest.raises(EmailTakenError):
        await create_user(db, name="Outra", email="ana@example.com")
```

Cubra em toda função pública: caminho feliz, not found, violação de regra (duplicado, inválido).

## Modelo: teste de rota

```python
@pytest.fixture
async def client(db: AsyncSession, test_database_url: str) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        Settings(_env_file=None, database_url=test_database_url, redis_addr="127.0.0.1:1")
    )
    app.dependency_overrides[get_session] = lambda: db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ('{"name":"Ana","email":"ana@example.com"}', 201),
        ('{"name":"Ana"}', 422),
        ("{", 400),
    ],
    ids=["válido", "email faltando", "json quebrado"],
)
async def test_post_users(client: httpx.AsyncClient, body: str, status: int) -> None:
    response = await client.post(
        "/api/users", content=body, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == status
```

Em toda rota, cubra: sucesso, input inválido, not found (quando há ID) e o formato de erro do contrato:
`{ "error": { "code": "...", "message": "..." } }`

## Regras

- Testes de service e rota usam o banco real de teste (`TEST_DATABASE_URL`), nunca mock de banco.
- Nada de `pytest.mark.skip` para fazer passar.
- Teste nomeado pelo comportamento: `test_create_user_email_duplicado`, não `test_create_user_2`.
