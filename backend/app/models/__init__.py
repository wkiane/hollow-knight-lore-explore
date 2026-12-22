"""Models SQLAlchemy. Importe cada model novo aqui para o Alembic enxergar."""

from app.models.base import Base
from app.models.conversation import Conversation, Turn, Usage
from app.models.passage import Passage

__all__ = ["Base", "Conversation", "Passage", "Turn", "Usage"]
