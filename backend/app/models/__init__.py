"""Models SQLAlchemy. Importe cada model novo aqui para o Alembic enxergar."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
