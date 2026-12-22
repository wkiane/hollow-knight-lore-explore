from sqlalchemy import text

from tests.db import rollback_session

HAS_TABLE = text("SELECT to_regclass('rollback_probe') IS NOT NULL")


async def test_sessao_de_teste_desfaz_ate_o_que_teve_commit(test_database_url: str) -> None:
    async with rollback_session(test_database_url) as db:
        await db.execute(text("CREATE TABLE rollback_probe (id int)"))
        await db.commit()
        assert await db.scalar(HAS_TABLE) is True

    async with rollback_session(test_database_url) as db:
        assert await db.scalar(HAS_TABLE) is False
