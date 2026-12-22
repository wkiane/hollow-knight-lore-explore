"""Configuração lida das variáveis de ambiente (e do .env, em dev)."""

from typing import Annotated

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_CORS_ORIGINS = ["http://localhost:5173"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
        # O erro de validação mostraria o valor recebido, que pode ter senha.
        hide_input_in_errors=True,
    )

    app_port: int = 3000
    database_url: str
    redis_addr: str
    redis_prefix: str = ""
    cors_origins: Annotated[list[str], NoDecode] = DEFAULT_CORS_ORIGINS
    # Sem as duas, a API sobe e só o /api/chat fica fora (503).
    opencode_api_key: SecretStr | None = None
    llm_model: str | None = None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return [part.strip() for part in value.split(",") if part.strip()] or DEFAULT_CORS_ORIGINS

    @field_validator("cors_origins")
    @classmethod
    def _refuse_wildcard(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError('CORS_ORIGINS não aceita "*"; liste as origens')
        return value
