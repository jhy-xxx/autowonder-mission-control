"""Settings must come from the environment and never expose secrets in repr."""

import pytest
from app.config import ConfigError, Settings

BASE_ENV = {
    "AW_BASE_URL": "https://platform.example/",
    "AW_USERNAME": "operator",
    "AW_PASSWORD": "top-secret",
}


def test_from_env_reads_required_values() -> None:
    settings = Settings.from_env(BASE_ENV)

    assert settings.base_url == "https://platform.example"
    assert settings.username == "operator"
    assert settings.password == "top-secret"
    assert settings.workspace_id is None
    assert settings.dispatch_interval == 2.0
    assert settings.resource_interval == 10.0


def test_from_env_reads_optional_overrides() -> None:
    env = {
        **BASE_ENV,
        "AW_WORKSPACE_ID": "  ws-42  ",
        "AW_DISPATCH_INTERVAL": "0.5",
        "AW_RESOURCE_INTERVAL": "7",
        "AW_REQUEST_TIMEOUT": "3.5",
    }

    settings = Settings.from_env(env)

    assert settings.workspace_id == "ws-42"
    assert settings.dispatch_interval == 0.5
    assert settings.resource_interval == 7.0
    assert settings.request_timeout == 3.5


@pytest.mark.parametrize("missing", ["AW_BASE_URL", "AW_USERNAME", "AW_PASSWORD"])
def test_missing_required_value_raises(missing: str) -> None:
    env = dict(BASE_ENV)
    env.pop(missing)

    with pytest.raises(ConfigError, match=missing):
        Settings.from_env(env)


@pytest.mark.parametrize("key", ["AW_BASE_URL", "AW_USERNAME", "AW_PASSWORD"])
def test_blank_required_value_raises(key: str) -> None:
    env = {**BASE_ENV, key: "   "}

    with pytest.raises(ConfigError, match=key):
        Settings.from_env(env)


@pytest.mark.parametrize(
    "key,value",
    [
        ("AW_DISPATCH_INTERVAL", "not-a-number"),
        ("AW_RESOURCE_INTERVAL", "0"),
        ("AW_REQUEST_TIMEOUT", "-1"),
    ],
)
def test_invalid_numeric_overrides_raise(key: str, value: str) -> None:
    env = {**BASE_ENV, key: value}

    with pytest.raises(ConfigError, match=key):
        Settings.from_env(env)


def test_password_is_hidden_from_repr() -> None:
    settings = Settings.from_env(BASE_ENV)

    assert "top-secret" not in repr(settings)
    assert "operator" in repr(settings)
