"""Carrega os XML de data/raw no banco. Rode com `make import-wiki`."""

import asyncio
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database import create_engine
from app.services.lore import replace_passages
from app.services.wiki import parse_page, read_pages

RAW_FOLDER = Path(__file__).parent.parent / "data" / "raw"


async def main() -> None:
    pages = read_pages(RAW_FOLDER)
    passages = [p for title, (rev, text) in pages.items() for p in parse_page(title, rev, text)]
    if not passages:
        sys.exit(f"Nenhuma página com conteúdo em {RAW_FOLDER}. O banco não foi alterado.")

    engine = create_engine(Settings().database_url)
    try:
        async with AsyncSession(engine) as db:
            await replace_passages(db, passages)
    finally:
        await engine.dispose()
    print(f"{len(pages)} páginas importadas, {len(passages)} trechos.")


if __name__ == "__main__":
    asyncio.run(main())
