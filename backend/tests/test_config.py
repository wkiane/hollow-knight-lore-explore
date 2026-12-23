import pytest
from pydantic import ValidationError

from app.config import Settings

LIMITS = ("CHAT_LIMIT_PER_MINUTE", "CHAT_LIMIT_PER_DAY", "CHAT_LIMIT_GLOBAL_PER_DAY")
REQUIRED = {
    "DATABASE_URL": "postgresql+psycopg://u:segredo@localhost:5432/db",
    "REDIS_ADDR": "localhost:6379",
}


def load(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> Settings:
    for key in ("DATABASE_URL", "REDIS_ADDR", "REDIS_PREFIX", "CORS_ORIGINS", *LIMITS):
        monkeypatch.setenv(key, env.get(key, ""))
    return Settings(_env_file=None)


def test_le_todas_as_variaveis(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load(
        monkeypatch,
        REQUIRED
        | {
            "REDIS_PREFIX": "proj",
            "CORS_ORIGINS": "http://a.test, http://b.test",
            "CHAT_LIMIT_PER_MINUTE": "1",
            "CHAT_LIMIT_PER_DAY": "2",
            "CHAT_LIMIT_GLOBAL_PER_DAY": "3",
        },
    )

    assert settings.database_url == REQUIRED["DATABASE_URL"]
    assert settings.redis_addr == "localhost:6379"
    assert settings.redis_prefix == "proj"
    assert settings.cors_origins == ["http://a.test", "http://b.test"]
    assert settings.chat_limit_per_minute == 1
    assert settings.chat_limit_per_day == 2
    assert settings.chat_limit_global_per_day == 3


def test_usa_padroes_quando_opcionais_faltam(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load(monkeypatch, REQUIRED)

    assert settings.cors_origins == ["http://localhost:5180"]
    assert settings.chat_limit_per_minute == 10
    assert settings.chat_limit_per_day == 200
    assert settings.chat_limit_global_per_day == 1000


@pytest.mark.parametrize("name", LIMITS)
@pytest.mark.parametrize("value", ["0", "-1", "abc"])
def test_limite_de_perguntas_invalido_e_recusado(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    with pytest.raises(ValidationError, match=name.lower()):
        load(monkeypatch, REQUIRED | {name: value})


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
