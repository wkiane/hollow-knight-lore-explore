import pytest
from pydantic import ValidationError

from app.config import Settings

REQUIRED = {
    "DATABASE_URL": "postgresql+psycopg://u:segredo@localhost:5432/db",
    "REDIS_ADDR": "localhost:6379",
}


def load(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> Settings:
    for key in ("APP_PORT", "DATABASE_URL", "REDIS_ADDR", "REDIS_PREFIX", "CORS_ORIGINS"):
        monkeypatch.setenv(key, env.get(key, ""))
    return Settings(_env_file=None)


def test_le_todas_as_variaveis(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load(
        monkeypatch,
        REQUIRED
        | {
            "APP_PORT": "4000",
            "REDIS_PREFIX": "proj",
            "CORS_ORIGINS": "http://a.test, http://b.test",
        },
    )

    assert settings.app_port == 4000
    assert settings.database_url == REQUIRED["DATABASE_URL"]
    assert settings.redis_addr == "localhost:6379"
    assert settings.redis_prefix == "proj"
    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_usa_padroes_quando_opcionais_faltam(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load(monkeypatch, REQUIRED)

    assert settings.app_port == 3100
    assert settings.cors_origins == ["http://localhost:5180"]


@pytest.mark.parametrize("missing", ["DATABASE_URL", "REDIS_ADDR"])
def test_erro_quando_obrigatoria_falta(monkeypatch: pytest.MonkeyPatch, missing: str) -> None:
    with pytest.raises(ValidationError, match=missing.lower()):
        load(monkeypatch, {k: v for k, v in REQUIRED.items() if k != missing})


@pytest.mark.parametrize("value", [" ", ",", " , ,  "])
def test_cors_origins_vazio_usa_padrao(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    settings = load(monkeypatch, REQUIRED | {"CORS_ORIGINS": value})

    assert settings.cors_origins == ["http://localhost:5180"]


def test_cors_origins_curinga_e_recusado(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        load(monkeypatch, REQUIRED | {"CORS_ORIGINS": "http://localhost:5180,*"})


def test_erro_de_config_nao_mostra_a_senha(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError) as exc:
        load(monkeypatch, {"DATABASE_URL": REQUIRED["DATABASE_URL"]})

    assert "segredo" not in str(exc.value)
