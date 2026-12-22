from sqlalchemy import BigInteger, Computed, Index
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Passage(Base):
    """Trecho de uma página da wiki, com o que é preciso para citar a fonte."""

    __tablename__ = "passages"
    __table_args__ = (Index("ix_passages_search", "search", postgresql_using="gin"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    page: Mapped[str]
    section: Mapped[str]
    text: Mapped[str]
    url: Mapped[str]
    revision_id: Mapped[int] = mapped_column(BigInteger)
    # Título pesa mais que seção, que pesa mais que o texto.
    search: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', page), 'A') || "
            "setweight(to_tsvector('english', section), 'B') || "
            "setweight(to_tsvector('english', text), 'C')",
            persisted=True,
        ),
        deferred=True,
    )
